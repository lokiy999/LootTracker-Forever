#!/usr/bin/env python3
"""Wowhead's Forever tooltips (items, units) and names (objects) for the item database /db/: a cache for build_db.py.

    python3 wowhead_details.py [max lookups] [data dir]

Reads the ids to look up from <data dir>/db-wanted.json, which build_db.py writes: {"item": [...], "unit": [...], "object": [...]}.
Keeps the answers in <data dir>/wowhead-details.json: {"item": {id: {"n": name, "q": quality, "i": icon, "h": tooltip}},
"unit": {id: {"n": name, "l": tooltip lines}}, "object": {id: name}, "npc": {id: name}}; null = Wowhead doesn't know it. ("npc"
is the units' names alone, filled along with "unit": build_site.py reads it.) Only what isn't there yet is asked for, one at a
time with a pause. The tooltip is kept as Wowhead sent it (without comments), so build_db.py can read more out of it later
without asking again. Prints "looked up N; M left".
"""
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

URL = "https://nether.wowhead.com/forever/tooltip/{}/{}"
KINDS = ("item", "object", "unit", "npc")
PAUSE = 0.5  # seconds between lookups
MAX_FAILED = 5  # Wowhead is away or refuses: don't keep knocking


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def write(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(path + ".tmp", path)


def lookup(kind, iid):
    """What the cache keeps of one item, NPC or object; None when Wowhead doesn't know it"""
    req = urllib.request.Request(URL.format("npc" if kind == "unit" else kind, iid), headers={"User-Agent": "forever-loot-site/1"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    if not d.get("name"):
        return None
    if kind == "unit":  # "Level 50 - 51 Humanoid (Elite)", then its family or title
        rows = re.findall(r"<tr><td>(.*?)</td></tr>", d.get("tooltip") or "", flags=re.S)[1:]
        return {"n": d["name"], "l": [html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in rows]}
    if kind != "item":
        return d["name"]
    return {"n": d["name"], "q": d.get("quality"), "i": d.get("icon"), "h": re.sub(r"<!--.*?-->", "", d.get("tooltip") or "", flags=re.S)}


def run(limit, data, fetch=lookup, pause=PAUSE):
    path = os.path.join(data, "wowhead-details.json")
    wanted, cache = load(os.path.join(data, "db-wanted.json"), {}), load(path, {})
    for kind in KINDS:
        cache.setdefault(kind, {})
    todo = [(kind, i) for kind in KINDS for i in wanted.get(kind, []) if str(i) not in cache[kind]]
    done = failed = 0
    for kind, i in todo[:limit]:
        try:
            cache[kind][str(i)] = d = fetch(kind, i)
            if kind == "unit":
                cache["npc"][str(i)] = d["n"] if d else None
            done += 1
        except Exception as e:  # noqa: BLE001 - tried again next time
            failed += 1
            print(f"{kind} {i}: {e}", file=sys.stderr)
            if failed >= MAX_FAILED:
                break
        if done % 100 == 99:
            write(path, cache)
        time.sleep(pause)
    if done:
        write(path, cache)
    return f"looked up {done}; {len(todo) - done} left"


if __name__ == "__main__":
    a = sys.argv[1:]
    print(run(int(a[0]) if a else 200, a[1] if len(a) > 1 else "/home/lokiy/forever-data"))
