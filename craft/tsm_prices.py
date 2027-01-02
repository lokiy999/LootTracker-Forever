#!/usr/bin/env python3
"""Fetches TradeSkillMaster's free public price files (https://tradeskillmaster.com/public-data) for Lokiy's Auction House
(EU, Normal Horde) and for all of the EU, and keeps them in DATA/tsm-prices.json. server.py hands them out, signed in
only, as "tsmPrices".

TSM's terms for these files: credit "Pricing data from TradeSkillMaster" with a link wherever the prices are shown to
others; no selling and no republishing in bulk (so never write this file into the web root); download each file at most
once per update. So each file is asked for at most once an hour, and only if it changed (ETag): otherwise TSM answers
"304, nothing new" and sends nothing.

Runs from server/cron.sh every 5 minutes; most runs find nothing due. A download that fails or looks wrong changes
nothing: the last good prices stay, and it is tried again an hour later. The two files don't depend on each other.

  python3 craft/tsm_prices.py [--now]     --now: ask even if the last time was less than an hour ago
Prints one line when something was fetched or went wrong. Ends with 1 when something went wrong.
"""
import csv
import io
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

DATA = os.environ.get("FOREVER_CRAFT_DATA", "/home/lokiy/forever-craft-data")
BASE = os.environ.get("FOREVER_TSM_BASE", "https://public-data.tradeskillmaster.com/forever")
# name: (address, the columns kept: column -> whole number?)
FILES = {
    "realm": ("eu/realm/normal-horde/items.csv", {"marketValue": True, "minBuyout": True}),
    "eu": ("eu/region/items.csv", {"marketValue": True, "saleRate": False, "soldPerDay": False}),
}
EVERY = 3600 - 60  # seconds between two questions for one file; a little less than an hour, as cron runs every 5 minutes
TIMEOUT = 20
MAX_BYTES = 10 * 1024 * 1024  # the files are about 0.6 MB
MIN_ITEMS = 1000  # they have about 8,000
MAX_PRICE = 10 ** 11  # copper, as in craftprofit.py
MAX_SHIFT = 5  # all prices together this many times up or down since the last file: the file is in another unit


class Wrong(ValueError):
    pass


def parse(raw, cols, now, before=None):
    """The file's bytes -> (updated, {item ID: [the kept columns]}). Raises Wrong when it doesn't look like the prices."""
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        missing = {"itemId", "updatedAt", *cols} - set(reader.fieldnames or [])
        if missing:
            raise Wrong(f"no column {', '.join(sorted(missing))}")
        out, bad, updated = {}, 0, 0
        for r in reader:
            try:
                i = int(r["itemId"])
                row = [int(float(r[c] or 0)) if whole else round(float(r[c]), 3) if r[c] else None for c, whole in cols.items()]
                t = int(datetime.fromisoformat(r["updatedAt"].replace("Z", "+00:00")).timestamp())
                if i <= 0 or not all(v is None or 0 <= v <= MAX_PRICE for v in row):
                    raise ValueError
            except (ValueError, TypeError, AttributeError, OverflowError):
                bad += 1
                continue
            updated = max(updated, t)
            if row[0]:
                out[i] = row
    except (UnicodeDecodeError, csv.Error) as e:
        raise Wrong(f"not a CSV file ({e})")
    if len(out) < MIN_ITEMS:
        raise Wrong(f"only {len(out)} items with a price")
    if bad > 0.02 * (len(out) + bad):
        raise Wrong(f"{bad} rows can't be read")
    if updated > now + 3600:
        raise Wrong("its time is in the future")
    if before and before.get("items"):
        old = before["items"]
        if updated < before["updated"]:
            raise Wrong("it is older than the prices here")
        if len(out) < len(old) / 2:
            raise Wrong(f"only {len(out)} items, {len(old)} before")
        both = [out[i][0] / old[str(i)][0] for i in out if str(i) in old]
        shift = statistics.median(both) if both else 0
        if not 1 / MAX_SHIFT < shift < MAX_SHIFT:
            raise Wrong(f"prices are {shift:.2f} times what they were")
    return updated, out


def fetch(url, before):
    """(bytes, etag), or (None, etag) when the file hasn't changed since the last download"""
    headers = {"User-Agent": "price-fetch/1.0"}
    if before and before.get("etag"):
        headers["If-None-Match"] = before["etag"]
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=TIMEOUT) as r:
            raw = r.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise Wrong("the file is far too big")
            return raw, r.headers.get("ETag")
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None, before.get("etag")
        raise


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def run(path, now=None, force=False):
    """-> (what to log, did anything go wrong)"""
    now = int(now or time.time())
    data, said, wrong, asked = load(path), [], False, False
    for name, (address, cols) in FILES.items():
        have = data.get(name) or {}
        if not force and 0 <= now - have.get("asked", 0) < EVERY:
            continue
        asked = True
        new = {**have, "asked": now}
        try:
            raw, etag = fetch(f"{BASE}/{address}", have)
            if raw is not None:
                new["etag"] = etag  # also of a file that is refused below: the same one isn't downloaded again
                updated, items = parse(raw, cols, now, have)
                new.update(updated=updated, items={str(i): row for i, row in sorted(items.items())})
                said.append(f"{name} {len(items)} items, {(now - updated) // 60} min old")
        except Exception as e:  # noqa: BLE001  whatever it is: the last good prices stay
            wrong = True
            said.append(f"{name} failed, kept the old prices: {type(e).__name__}: {str(e)[:200]}")
        data[name] = new
    if asked:
        part = path + ".part"
        with open(part, "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"))
        os.replace(part, path)
    return "TSM prices: " + "; ".join(said) if said else "", wrong


def for_site(path):
    """What server.py hands out: {realm, updated, prices: {id: [market value, lowest buyout or 0]}, euUpdated, eu: {id:
    [market value, sale rate, sold per day (null: not known)]}}, or None before the first download"""
    d = load(path)
    realm, eu = d.get("realm") or {}, d.get("eu") or {}
    if not realm.get("items") and not eu.get("items"):
        return None
    return {"realm": "EU Normal Horde", "updated": realm.get("updated"), "prices": realm.get("items") or {},
            "euUpdated": eu.get("updated"), "eu": eu.get("items") or {}}


if __name__ == "__main__":
    line, failed = run(os.path.join(DATA, "tsm-prices.json"), force="--now" in sys.argv[1:])
    if line:
        print(line)
    sys.exit(1 if failed else 0)
