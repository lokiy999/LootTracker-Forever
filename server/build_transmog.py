#!/usr/bin/env python3
"""The data of forever.lokiy.dev/transmog/: every look (transmog appearance) the game lists, and which ones Lokiy has.

    python3 build_transmog.py [data dir] [web root] [player]

Reads the player's newest approved upload that has `looks` (addon 0.8.0, docs/FORMAT.md), the game tables
(transmog_tables.py), the sides and classes of quests and vendors (transmog_sides.py, optional), and Wowhead's tooltips: the item database's (wowhead-details.json, only read) and its own for the
rest, <data dir>/transmog/wowhead-details.json, which wowhead_details.py fills from the db-wanted.json written there.
Writes <web root>/transmog/data.json, and total.json for the crafting page's overview, only when they changed. Without `looks` in any upload yet: the tables' looks, none
collected, and "read" is 0.
"""
import glob
import gzip
import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from looks import unpack  # noqa: E402
from luadata import Parser, as_list  # noqa: E402

CATS = ["Head", "Shoulders", "Cloaks", "Chest", "Shirts", "Tabards", "Wrists", "Hands", "Waist", "Legs", "Feet", "Wands",
        "Axes (1H)", "Swords (1H)", "Maces (1H)", "Daggers", "Fist weapons", "Shields", "Off-hands",
        "Axes (2H)", "Swords (2H)", "Maces (2H)", "Staves", "Polearms", "Bows", "Guns", "Crossbows"]
SOURCES = {1: "drop", 2: "quest", 3: "vendor", 4: "drop", 7: "achievement", 8: "crafted"}  # any other: not known
DROP = re.compile(r"Dropped by: ([^<]+)<")
LEVEL = re.compile(r"Requires Level (?:<!--.*?-->)?(\d+)")
# The PvP sets, by rank: some of their vendors aren't in any table. "Sergeant" is a rank of both sides
RANKS = re.compile(r"(?:Premier )?(?:((?:Grand |Field )?Marshal|(?:Lieutenant )?Commander|Knight(?:-\w+)?|(?:Master Sergeant|Sergeant Major))|"
                   r"((?:High )?Warlord|(?:Lieutenant )?General|Champion|Centurion|Legionnaire|(?:Blood|Stone) Guard|(?:First|Senior) Sergeant))'s ")
# "Requires <reputation> - Exalted" in a tooltip, for the reputations only one side can have
REPS = re.compile(r">\s*(?:(Theramore Expeditionary Force|The League of Arathor|Stormpike Guard|Silverwing Sentinels|Azeroth Commerce Authority)|"
                  r"(Darkspear Raiders|The Defilers|Frostwolf Clan|Warsong Outriders|Durotar Supply and Logistics))\s*(?:<[^>]*>\s*)*- \w")
CHANCE = re.compile(r"Drop Chance: ([\d.]+)%")
CLASSES = {"Warrior": 1, "Paladin": 2, "Hunter": 4, "Rogue": 8, "Priest": 16, "Shaman": 64, "Mage": 128, "Warlock": 256, "Druid": 1024}
EVERY = sum(CLASSES.values())
USABLE = re.compile(r">Classes: (.*?)</div>", re.S)
START = '["looks"] = {'


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def write(path, data):
    """-> True when the file changed. Moved in whole."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return False
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".tmp", path)
    return True


def cut_looks(text):
    """The `looks` table alone: reading the whole file takes a minute. Its strings hold only digits, letters and spaces
    (validate.py), so its braces can be counted."""
    at = text.find("\n" + START)
    if at < 0:
        return None
    begin = at + len(START)
    depth = 0
    for m in re.compile(r"[{}]").finditer(text, begin):
        depth += 1 if m.group() == "{" else -1
        if not depth:
            return Parser("looks = " + text[begin:m.end()]).parse_file()["looks"]
    return None


def newest_looks(data, player):
    for path in sorted(glob.glob(os.path.join(data, "approved", player, "*.lua.gz")), key=os.path.getmtime, reverse=True):
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            found = cut_looks(f.read())
        if found:
            return found
    return None


def drop_of(tooltip):
    who, chance = DROP.search(tooltip or ""), CHANCE.search(tooltip or "")
    return [html.unescape(who.group(1)).strip(), float(chance.group(1)) if chance else None] if who else None


def side_of(item, name, kind, drop, sold, sides, tooltip=""):
    """Who can get the item: 1 Alliance, 2 Horde, 3 both, 0 no source known. A source whose side isn't known counts as both."""
    rep = REPS.search(tooltip or "")
    if rep:
        return 1 if rep.group(1) else 2
    if drop or SOURCES.get(kind) in ("drop", "crafted", "achievement"):
        return 3
    side = sides["quest"].get(str(item), 3 if kind == 2 else 0)
    if sold or kind == 3:
        rank = RANKS.match(name)
        if rank:
            return side | (1 if rank.group(1) else 2)
        for n, _ in sold:
            side |= sides["npc"].get(str(n), 3)
        if not sold:
            side |= sides["sold"].get(str(item), 3)
    return side


def classes_of(item, kind, drop, sold, sides, tooltip):
    """Which classes can get the item (bits, CLASSES): those that can use it, and for a quest reward those that can do a quest for it"""
    found = USABLE.search(tooltip or "")
    mask = sum(CLASSES.get(n.strip(), 0) for n in re.sub(r"<[^>]*>", "", found.group(1)).split(",")) if found else 0
    mask = mask or EVERY
    if not drop and not sold and SOURCES.get(kind) in ("quest", None):
        mask = mask & sides.get("cls", {}).get(str(item), EVERY) or mask
    return mask


def build(saved, tables, wow, npcs, sides=None):
    """saved = the upload's looks or None; wow = {item ID: Wowhead's answer}; npcs = {NPC ID: name}; sides = transmog_sides.py's"""
    sides = sides or {"quest": {}, "npc": {}, "sold": {}}
    saved = saved or {}
    items = {int(k): v for k, v in tables["items"].items()}
    vendors = {int(k): v for k, v in tables["vendors"].items()}
    owned = set(unpack(as_list(saved.get("owned"))))
    by_look, have = {}, set()
    for src, (look, item, kind) in ((int(k), v) for k, v in tables["sources"].items()):
        if src in owned:
            have.add(look)
        if item in items:
            by_look.setdefault(look, []).append((src, item, kind))
    # Without the game's list only looks with a named item count: the tables also hold many that were never used
    named = {look for look, srcs in by_look.items() if any(items[i][0] for _, i, _ in srcs)}
    listed = {(r["cat"], look) for r in as_list(saved.get("list")) for look in unpack(as_list(r["ids"]))}
    known, no_list = {look for _, look in listed}, not listed
    # A look the game's list lacks still counts when it's collected; without any list, the tables' looks do
    for look, srcs in by_look.items():
        if (items[srcs[0][1]][0] or "").startswith("Hidden "):  # "show nothing in this slot", not a look
            continue
        if look not in known and (look in have or no_list and look in named):
            listed.add((items[srcs[0][1]][3], look))
    rows, wanted_npcs, wanted_items = [], set(), set()
    for cat, look in sorted(listed):
        out = []
        for src, item, kind in by_look.get(look, []):
            name, q, level, _, armor = items[item]
            w = wow.get(str(item)) or {}
            wanted_items.add(item)
            if not name:
                # Nobody knows it: not in the game, unless it's collected
                if not w and src not in owned:
                    continue
                found = LEVEL.search(w.get("h") or "")
                name, q, level = w.get("n") or f"Item {item}", w.get("q", 1), int(found.group(1)) if found else 0
            sold = vendors.get(src, [])
            wanted_npcs.update(v[0] for v in sold)
            drop = drop_of(w.get("h"))
            where = SOURCES.get(kind) or ("drop" if drop else "vendor" if sold else None)
            out.append([item, name, q, level, w.get("i"), armor, where, int(src in owned), drop or 0,
                        [[npcs.get(str(n)) or f"NPC {n}", zone] for n, zone in sold[:3]],
                        side_of(item, name, kind, drop, sold, sides, w.get("h")),
                        classes_of(item, kind, drop, sold, sides, w.get("h")) % EVERY])
        # The item shown first: a collected one, then one whose source is known, the easiest to wear
        out.sort(key=lambda i: (-i[7], i[6] is None, not (i[8] or i[9]), i[3], i[0]))
        side = 0
        for i in out:
            side |= i[10]
        cls = 0
        for i in [i for i in out if i[10]] or out:
            cls |= i[11] or EVERY
        rows.append([look, cat, int(look in have), out, side or 3, cls % EVERY])
    return {"read": saved.get("t") or 0, "build": tables["build"], "listBuild": saved.get("build"), "sources": len(owned),
            "unknown": len(owned - {int(k) for k in tables["sources"]}), "cats": CATS, "looks": rows}, sorted(wanted_npcs), wanted_items


def main():
    a = sys.argv[1:]
    data = a[0] if a else "/home/lokiy/forever-data"
    web = a[1] if len(a) > 1 else "/var/www/forever"
    player = a[2] if len(a) > 2 else "Lokiy"
    own = os.path.join(data, "transmog")
    tables = load(os.path.join(own, "tables.json"))
    if not tables:
        sys.exit("no game tables yet: run transmog_tables.py")
    shared, mine = load(os.path.join(data, "wowhead-details.json"), {}), load(os.path.join(own, "wowhead-details.json"), {})
    wow = {**mine.get("item", {}), **shared.get("item", {})}
    npcs = {**mine.get("npc", {}), **shared.get("npc", {})}
    page, wanted_npcs, wanted_items = build(newest_looks(data, player), tables, wow, npcs, load(os.path.join(own, "sides.json")))
    want = {"item": sorted(wanted_items - {int(k) for k in shared.get("item", {})}),
            "npc": [n for n in wanted_npcs if str(n) not in shared.get("npc", {})]}
    write(os.path.join(own, "db-wanted.json"), want)
    left = sum(1 for kind, ids in want.items() for i in ids if str(i) not in mine.get(kind, {}))
    changed = write(os.path.join(web, "transmog", "data.json"), page)
    write(os.path.join(web, "transmog", "total.json"), {"have": sum(r[2] for r in page["looks"]), "total": len(page["looks"]), "read": page["read"]})
    print(f"transmog: {sum(r[2] for r in page['looks'])} of {len(page['looks'])} looks, {left} lookups to do"
          f"{'' if changed else ', nothing changed'}")


if __name__ == "__main__":
    main()
