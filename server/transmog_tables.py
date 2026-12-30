#!/usr/bin/env python3
"""The game's own item and look tables for the transmog page (/transmog/), from wago.tools, which publishes them per game build.

    python3 transmog_tables.py <game version, like 1.60.1.71619> [data dir]

Run it by hand after a game update; the version is in .build.info in the World of Warcraft folder. Writes
<data dir>/transmog/tables.json for build_transmog.py:
    build    the version
    sources  {look source ID: [look ID, item ID, source type]}   ItemModifiedAppearance: one per item
    items    {item ID: [name, quality, required level, category, armour type]}   every item with a look. The public table
             lacks what the server sends later (most of Forever's own items): those have null for the first three
    vendors  {look source ID: [[NPC ID, zone or null], ...]}
Category: 1 Head to 27 Crossbows (Enum.TransmogCollectionType, as in docs/FORMAT.md "Looks").
"""
import csv
import io
import json
import os
import re
import sys
import urllib.request

URL = "https://wago.tools/db2/{}/csv?build={}"
ARMOR = {1: 1, 3: 2, 16: 3, 5: 4, 20: 4, 4: 5, 19: 6, 9: 7, 10: 8, 6: 9, 7: 10, 8: 11}  # inventory type -> category
WEAPON = {19: 12, 0: 13, 7: 14, 4: 15, 15: 16, 13: 17, 1: 20, 8: 21, 5: 22, 10: 23, 6: 24, 2: 25, 3: 26, 18: 27}  # subclass -> category
SHIELD, HELD = 14, 23
TYPES = {1: "cloth", 2: "leather", 3: "mail", 4: "plate"}


def category(cls, sub, inv):
    if cls == 4:
        return 18 if inv == SHIELD else 19 if inv == HELD else ARMOR.get(inv)
    return WEAPON.get(sub) if cls == 2 else None


def fetch(table, build):
    req = urllib.request.Request(URL.format(table, build), headers={"User-Agent": "forever-loot-site/1"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return list(csv.DictReader(io.StringIO(r.read().decode("utf-8"))))


def make(build, get=fetch):
    sources = {int(r["ID"]): [int(r["ItemAppearanceID"]), int(r["ItemID"]), int(r["TransmogSourceTypeEnum"])]
               for r in get("ItemModifiedAppearance", build)}
    with_look = {str(v[1]) for v in sources.values()}
    names = {r["ID"]: [r["Display_lang"], int(r["OverallQualityID"]), int(r["RequiredLevel"])]
             for r in get("ItemSparse", build) if r["ID"] in with_look and r["Display_lang"]}
    items = {}
    for b in get("Item", build):
        cat = b["ID"] in with_look and category(int(b["ClassID"]), int(b["SubclassID"]), int(b["InventoryType"]))
        if cat:
            armor = TYPES.get(int(b["SubclassID"])) if b["ClassID"] == "4" and cat not in (3, 5, 6, 18, 19) else None
            items[int(b["ID"])] = [*names.get(b["ID"], (None, None, None)), cat, armor]
    zones = {r["ID"]: r["AreaName_lang"] for r in get("AreaTable", build)}
    info = {r["ID"]: int(r["ItemModifiedAppearanceID"]) for r in get("CollectableSourceInfo", build)}
    vendors = {}
    for r in get("CollectableSourceVendorSparse", build):
        src, who = info.get(r["CollectableSourceInfoID"]), int(r["CreatureID"])
        if src in sources and who and all(who != v[0] for v in vendors.setdefault(src, [])):
            vendors[src].append([who, zones.get(r["AreaTableID"])])
    return {"build": build, "sources": sources, "items": items, "vendors": {k: v for k, v in vendors.items() if v}}


def main():
    if len(sys.argv) < 2 or not re.fullmatch(r"1\.\d+\.\d+\.\d+", sys.argv[1]):
        sys.exit("which game version? like 1.60.1.71619")
    folder = os.path.join(sys.argv[2] if len(sys.argv) > 2 else "/home/lokiy/forever-data", "transmog")
    t = make(sys.argv[1])
    if len(t["items"]) < 1000 or len(t["sources"]) < 1000:
        sys.exit("the tables are nearly empty: nothing written")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "tables.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(t, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(path + ".tmp", path)
    print(f"{t['build']}: {len(t['items'])} items, {len(t['sources'])} look sources, {len(t['vendors'])} with a vendor")


if __name__ == "__main__":
    main()
