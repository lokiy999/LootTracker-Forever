#!/usr/bin/env python3
"""build_site.py: disenchants whose item can't be right, and a corpse that drops two of the same item.

    python3 test_disenchants.py
"""
import json
import os
import sys
import tempfile

sys.argv = sys.argv[:1]  # build_site.py reads its own paths from the command line
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_site  # noqa: E402

GREEN, BLUE, EPIC, CLOTH, SHARD_IN, TRINKET, UNKNOWN = 1, 2, 3, 4, 5, 6, 7
DUST, ESSENCE, SHARD, CRYSTAL, MALLEABLE = 10940, 10939, 14344, 20725, 274030


def de(item, *gave):
    return {"type": "loot", "how": "gather", "skill": build_site.DISENCHANT, "from": item, "items": [{"id": g} for g in gave]}


def tip(name, slot):
    return f'<table><tr><td><b class="q3">{name}</b><br>{slot}</td></tr></table>'


CASES = [  # what went in, what came out, whether the item is kept
    (GREEN, (DUST,), True), (GREEN, (ESSENCE,), True), (GREEN, (SHARD,), True), (GREEN, (CRYSTAL,), False),
    (BLUE, (SHARD,), True), (BLUE, (CRYSTAL,), True), (BLUE, (DUST,), False), (BLUE, (ESSENCE,), False),
    (EPIC, (MALLEABLE, CRYSTAL), True), (EPIC, (SHARD,), True), (EPIC, (DUST,), False),
    (CLOTH, (DUST,), False),        # white
    (SHARD_IN, (SHARD,), False),    # blue, but not gear
    (TRINKET, (SHARD,), True),      # gear without an armour type
    (UNKNOWN, (DUST,), True),       # nothing known about it: kept
]
with tempfile.TemporaryDirectory() as tmp:
    build_site.DATA = tmp
    evs = [de(BLUE, DUST)]
    build_site.drop_wrong_disenchants(evs)
    assert evs[0]["from"] == BLUE, "without any cache nothing is known, so nothing is dropped"
    with open(os.path.join(tmp, "item-names.json"), "w") as f:
        json.dump({"1": ["Green", 2, 1], "2": ["Blue", 3, 1], "3": ["Epic", 4, 1], "4": ["Cloth", 1, 1], "9": None}, f)
    with open(os.path.join(tmp, "quality.json"), "w") as f:
        json.dump({"5": 3, "6": 3, "7": None}, f)
    with open(os.path.join(tmp, "wowhead-details.json"), "w") as f:
        json.dump({"item": {"2": {"h": tip("Blue", "Chest")}, "5": {"h": tip("Shard", "Crafting Reagent")},
                            "6": {"h": tip("Trinket", "Trinket")}, "7": {"h": None}}}, f)
    evs = [de(i, *gave) for i, gave, _ in CASES]
    build_site.drop_wrong_disenchants(evs)
    for (i, gave, keep), e in zip(CASES, evs):
        assert ("from" in e) == keep, (i, gave, keep, e)
        assert [x["id"] for x in e["items"]] == list(gave), e  # what it gave always stays


def corpse(n, t, g, *items):
    return {"id": f"P-1:{n}", "uploader": "A-R", "t": t, "type": "loot", "src": "mob", "npc": 50, "name": "Boss", "g": g, "zone": "Z",
            "wowhead": False, "items": [{"id": i, "count": 1, "q": 4} for i in items]}


d = build_site.build([corpse(1, 1000, "a", 8, 8), corpse(2, 2000, "b", 8), corpse(3, 3000, "c", 9)])
boss = d["mobs"][0]
helm = next(x for x in boss["drops"] if x["id"] == 8)
assert (boss["kills"], helm["times"], helm["count"]) == (3, 2, 3), boss  # 2 of 3 kills dropped it, 3 in all
assert next(i for i in d["items"] if i["id"] == 8)["mobs"][0]["times"] == 2, d["items"]
print("ok: impossible disenchant items, two of an item on one corpse")
