#!/usr/bin/env python3
"""Which side (Horde, Alliance) and classes quests, their rewards and vendors belong to, for the transmog page (/transmog/).

    python transmog_sides.py <AddOns folder> <output file>

Run it on the PC by hand, after a game update or when these addons have a newer version; the game's public tables don't say it.
Reads facts from two installed addons, only the side, the classes and which quest gives which item:
    QuestieDB        quests (races, classes, who starts them, rewards), NPCs (friendly to whom), who sells an item
    Polestar_ItemDB  quests with gear as a reward, their side and classes
Copy the output to <data dir>/transmog/sides.json on the server, then run build_transmog.py. Side: 1 Alliance, 2 Horde, 3 both.
    quest  {item ID: side}   rewards: every quest that gives the item, together
    npc    {NPC ID: side}
    sold   {item ID: side}   every vendor of the item, together
    cls    {item ID: classes}  rewards only some classes can get, every quest together; bits 1 Warrior, 2 Paladin, 4 Hunter,
                               8 Rogue, 16 Priest, 64 Shaman, 128 Mage, 256 Warlock, 1024 Druid
"""
import base64
import json
import os
import re
import sys

ALLIANCE, HORDE = 0x10000004D, 0x2000000B2  # the race masks of all races of a side, as the quests have them
CLASSES = 1503  # every class of the game; the addons also set bits of classes it doesn't have
FRIENDLY = {b"A": 1, b"H": 2, b"AH": 3}


def cbor(b, p=0):
    """-> (value, next position). QuestieDB's fields are CBOR; floats (map positions) aren't needed: ValueError"""
    kind, n = b[p] >> 5, b[p] & 31
    p += 1
    if kind == 7:
        if n in (20, 21, 22):
            return {20: False, 21: True, 22: None}[n], p
        raise ValueError(n)
    if 24 <= n <= 27:
        size = 1 << (n - 24)
        n, p = int.from_bytes(b[p:p + size], "big"), p + size
    elif n > 27:
        raise ValueError(n)
    if kind == 0:
        return n, p
    if kind == 1:
        return -1 - n, p
    if kind in (2, 3):
        return b[p:p + n], p + n
    out = []
    if kind == 4:
        for _ in range(n):
            v, p = cbor(b, p)
            out.append(v)
        return out, p
    if kind == 5:
        for _ in range(n):
            k, p = cbor(b, p)
            v, p = cbor(b, p)
            out.append((k, v))
        return dict(out), p
    raise ValueError(kind)


def field(table, n):
    """Field n of a Lua table: a list when its keys run from 1, else a map"""
    if isinstance(table, dict):
        return table.get(n)
    return table[n - 1] if isinstance(table, list) and len(table) >= n else None


def values(table):
    return list(table.values()) if isinstance(table, dict) else table or []


def questie(lines):
    """-> {"Quest": {ID: {field: value}}, "Npc": ..., "Item": ...}: "S" holds the plain fields, numbers the tables"""
    want = {"Quest": ("S", "2"), "Npc": ("S",), "Item": ("6", "14")}
    out = {k: {} for k in want}
    for line in lines:
        m = re.match(r"## X-(Quest|Npc|Item)-(\d+)-(\w+): (\S+)", line)
        if m and m[3] in want[m[1]]:
            out[m[1]].setdefault(int(m[2]), {})[m[3]] = cbor(base64.b64decode(m[4]))[0]
    return out


def polestar(lines):
    """-> {quest ID: (side, race mask, class mask, [item IDs])}"""
    out = {}
    for line in lines:
        m = re.match(r"(\d+)\t\S+ \S+ ([123]) \S+ (\d+) (\d+) \S+\|([\d,]*)\|([\d,]*)\|", line)
        if m:
            out[int(m[1])] = int(m[2]), int(m[3]), int(m[4]), [int(i) for i in f"{m[5]},{m[6]}".split(",") if i]
    return out


def of_races(mask):
    """The one side whose races may do it, else None"""
    side = bool((mask or 0) & ALLIANCE) | bool((mask or 0) & HORDE) << 1
    return side if side in (1, 2) else None


def make(q, pole):
    npc = {i: FRIENDLY[field(v.get("S"), 13)] for i, v in q["Npc"].items() if field(v.get("S"), 13) in FRIENDLY}

    def quest_side(i):
        mine, other = q["Quest"].get(i, {}), pole.get(i)
        races = of_races(field(mine.get("S"), 6)) or other and of_races(other[1])
        if races:
            return races
        if other:
            return other[0]
        side = 0
        for n in values(field(mine.get("2"), 1)):
            side |= npc.get(n, 3)
        return side or 3

    def quest_classes(i):
        a = (field(q["Quest"].get(i, {}).get("S"), 7) or 0) & CLASSES or CLASSES
        b = (pole[i][2] if i in pole else 0) & CLASSES or CLASSES
        return a & b or a

    gives = {}
    for i, (_, _, _, items) in pole.items():
        for item in items:
            gives.setdefault(item, set()).add(i)
    for item, v in q["Item"].items():
        for i in values(v.get("6")):
            gives.setdefault(item, set()).add(i)
    quest, sold, cls = {}, {}, {}
    for item, quests in gives.items():
        for i in quests:
            quest[item] = quest.get(item, 0) | quest_side(i)
            cls[item] = cls.get(item, 0) | quest_classes(i)
    for item, v in q["Item"].items():
        for n in values(v.get("14")):
            sold[item] = sold.get(item, 0) | npc.get(n, 3)
    return {"quest": quest, "npc": npc, "sold": sold, "cls": {k: v for k, v in cls.items() if v != CLASSES}}


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: transmog_sides.py <AddOns folder> <output file>")
    with open(os.path.join(sys.argv[1], "QuestieDB", "QuestieDB_Forever.toc"), encoding="utf-8") as f:
        q = questie(f)
    with open(os.path.join(sys.argv[1], "Polestar_ItemDB", "Forever.lua"), encoding="utf-8") as f:
        pole = polestar(f)
    out = make(q, pole)
    if len(out["quest"]) < 1000 or len(out["npc"]) < 1000 or len(pole) < 500:
        sys.exit("found nearly nothing: has an addon changed its format? Nothing written")
    with open(sys.argv[2], "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, separators=(",", ":"))
    print(", ".join(f"{len(v)} {k}" for k, v in out.items()))


if __name__ == "__main__":
    main()
