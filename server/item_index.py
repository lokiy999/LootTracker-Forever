#!/usr/bin/env python3
"""Names, qualities and vendor sell prices of every item the Forever pages show, for the search box and the item pages.

    python3 item_index.py [max lookups] [web root] [data dir] [collection cache dir]

Writes <web root>/items.json: {"updated": time, "items": {"id": [name, quality, sell]}}, sell = what a vendor pays
for one in copper (0 = can't be sold; left out while not looked up yet). The IDs come from loot.json (drops,
gathering, crafting, loot chat lines), collection/data.json and craft/catalog.json: all three are public already, so the
index holds nothing from the private TSM data. Names come from the catalog and the collection's Wowhead cache where
they have them; the sell price and the other names are looked up once at Wowhead Forever and kept in
<data dir>/item-names.json ({"id": [name, quality, sell]}, null = Wowhead doesn't know it). Run by server/cron.sh
after the data changed; an item not named yet still shows (Wowhead's script fills the name in) but isn't searchable.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CATALOG = os.path.join(HERE, "..", "craft", "catalog.json")
URL = "https://nether.wowhead.com/forever/tooltip/item/{}"
PAUSE = 0.5  # seconds between lookups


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


def loot_items(d):
    """{item id: quality or None} of everything loot.json names as an item"""
    out = {}

    def add(rows):
        for i in rows or []:
            if i.get("id"):
                out[i["id"]] = i.get("q") if i.get("q") is not None else out.get(i["id"])
    for key in ("items", "recent", "crafting"):
        add(d.get(key))
    for m in d.get("mobs", []):
        add(m.get("drops"))
    for g in d.get("gathering", []):
        add(g.get("items"))
        add(g.get("from"))
        for f in g.get("from") or []:
            add(f.get("got"))
        if g.get("source", {}).get("kind") == "item":
            add([g["source"]])
    for x in d.get("instances", []):
        add(x.get("drops"))
        for r in x.get("runList", []):
            add(r.get("got"))
            add(r.get("items"))
    for p in d.get("players", []):
        for key in ("loot", "gathered", "made"):
            add(p.get(key))
    return out


def sell_price(tooltip):
    """Copper a vendor pays for one, from Wowhead's tooltip; 0 when it has no sell price"""
    m = re.search(r"Sell Price:(.*?)</div>", tooltip or "", re.S)
    coins = dict(re.findall(r'class="money(gold|silver|copper)">([\d,]+)<', m.group(1))) if m else {}
    return sum(int(coins.get(k, "0").replace(",", "")) * v for k, v in (("gold", 10000), ("silver", 100), ("copper", 1)))


def lookup(iid):
    """[name, quality, sell] from Wowhead, None when it doesn't know the item"""
    req = urllib.request.Request(URL.format(iid), headers={"User-Agent": "forever-loot-site/1"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    return [d["name"], d.get("quality"), sell_price(d.get("tooltip"))] if d.get("name") else None


def build(limit, web, data, coll_dir, fetch=lookup, pause=PAUSE):
    cache_path = os.path.join(data, "item-names.json")
    cache = load(cache_path, {})
    loot = loot_items(load(os.path.join(web, "loot.json"), {}))
    cat = load(CATALOG, {"items": {}, "recipes": []})
    coll = load(os.path.join(web, "collection", "data.json"), {})
    seen = load(os.path.join(coll_dir, "items.json"), {})  # the collection's Wowhead cache: also private items, so names only
    ids = set(loot) | {int(i) for i in cat["items"]} | {r["item"] for r in cat["recipes"] if r.get("item")}
    ids |= {i["id"] for i in coll.get("items", [])}
    ids |= {w["id"] for c in coll.get("addon", {}).get("characters", []) for w in c.get("worn", [])}

    def known(i):
        a, b = cat["items"].get(str(i)), seen.get(str(i)) or {}
        if a and a[0]:
            return [a[0], a[1]]
        return [b["name"], b.get("quality")] if b.get("name") else None
    def done(i):  # looked up with its sell price, or Wowhead said it doesn't know it
        return str(i) in cache and (cache[str(i)] is None or len(cache[str(i)]) > 2)
    todo = sorted((i for i in ids if not done(i)), key=lambda i: (bool(known(i) or cache.get(str(i))), i))  # nameless ones first
    asked = failed = 0
    for i in todo[:limit]:
        asked += 1
        try:
            cache[str(i)] = fetch(i)
        except Exception as e:  # noqa: BLE001 - tried again next time
            failed += 1
            print(f"item {i}: {e}", file=sys.stderr)
            if failed >= 5:  # Wowhead is away or refuses: don't keep knocking
                break
        if asked % 100 == 0:
            write(cache_path, cache)
        time.sleep(pause)
    if asked:
        write(cache_path, cache)
    out = {}
    for i in sorted(ids):
        k = known(i) or cache.get(str(i))
        if k:
            out[str(i)] = [k[0], k[1] if k[1] is not None else loot.get(i), *(cache.get(str(i)) or [])[2:3]]
    write(os.path.join(web, "items.json"), {"updated": int(time.time()), "items": out})
    return f"item index: {len(out)} of {len(ids)} items named, looked up {asked}, {len(todo) - asked} left"


if __name__ == "__main__":
    a = sys.argv[1:]
    print(build(int(a[0]) if a else 200, a[1] if len(a) > 1 else "/var/www/forever",
                a[2] if len(a) > 2 else "/home/lokiy/forever-data", a[3] if len(a) > 3 else "/home/lokiy/forever-collection-data"))
