#!/usr/bin/env python3
"""Item qualities the uploads don't say, from Wowhead's tooltip service: a cache for build_site.py.

    python3 item_quality.py [data dir] [loot.json] [max lookups]

A loot chat line ("Osqq receives loot: [item]") is saved with the item ID only, so an item nobody in the uploads
looted themselves has no quality, and the site's quality filters can't place it. This looks up each such item once
at Wowhead (the same public data the page's tooltips load) and keeps the answer in <data dir>/quality.json
({"id": quality}). Items Wowhead doesn't know are kept as null so they aren't asked again. Run it by hand after a
build, then rebuild.
"""
import json
import os
import sys
import time
import urllib.request

DATA = sys.argv[1] if len(sys.argv) > 1 else "/home/lokiy/forever-data"
LOOT = sys.argv[2] if len(sys.argv) > 2 else "/var/www/forever/loot.json"
MAX = int(sys.argv[3]) if len(sys.argv) > 3 else 500
CACHE = os.path.join(DATA, "quality.json")
URL = "https://nether.wowhead.com/forever/tooltip/item/{}"
PAUSE = 0.5  # seconds between lookups


def load(path=CACHE):
    """{item id: quality or None} from the cache; empty when there is none yet."""
    try:
        with open(path, encoding="utf-8") as f:
            return {int(k): v for k, v in json.load(f).items()}
    except FileNotFoundError:
        return {}


def missing(d):
    """Item IDs in loot.json with no quality: in runs' loot chat lines and the recent drops list."""
    ids = {i["id"] for i in d.get("items", []) if i.get("q") is None}
    for ins in d.get("instances", []):
        for r in ins.get("runList", []):
            ids |= {g["id"] for g in r.get("got", []) if g.get("q") is None}
    ids |= {g["id"] for g in d.get("recent", []) if g.get("q") is None}
    return ids


def lookup(iid):
    req = urllib.request.Request(URL.format(iid), headers={"User-Agent": "forever-loot-site/1"})
    with urllib.request.urlopen(req, timeout=10) as r:
        q = json.load(r).get("quality")
    return q if isinstance(q, int) else None


def main():
    with open(LOOT, encoding="utf-8") as f:
        d = json.load(f)
    cache = load()
    todo = sorted(missing(d) - set(cache))[:MAX]
    for n, iid in enumerate(todo):
        try:
            cache[iid] = lookup(iid)
        except Exception as e:  # noqa: BLE001 - one failed lookup is tried again next time
            print(f"item {iid}: {e}", file=sys.stderr)
        time.sleep(PAUSE)
        if n % 50 == 49:
            print(f"{n + 1} / {len(todo)}")
    tmp = CACHE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({str(k): v for k, v in sorted(cache.items())}, f)
    os.replace(tmp, CACHE)
    print(f"looked up {len(todo)}; {len(cache)} items in {CACHE}")


if __name__ == "__main__":
    main()
