#!/usr/bin/env python3
"""build_transmog.py and transmog_tables.py on made-up tables and uploads: python3 server/test_build_transmog.py"""
import gzip
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from build_transmog import build, classes_of, cut_looks, drop_of, newest_looks, side_of  # noqa: E402
from looks import pack, unpack  # noqa: E402
from transmog_sides import cbor, make as make_sides, polestar, questie  # noqa: E402
from transmog_tables import category, make  # noqa: E402

# The ID text: what the addon writes (its harness checks the same function) comes back the same
assert unpack(["a 1 z"]) == [10, 11, 46] and pack([46, 10, 11]) == ["a 1 z"]
many = list(range(5, 60000, 37))
assert unpack(pack(many)) == many and max(map(len, pack(many))) <= 190
for bad in (["a  1"], ["-1"], ["a 0"], ["zzzzzz"], [5], ["A"], [""]):
    try:
        unpack(bad)
    except ValueError:
        continue
    raise AssertionError(bad)

assert [category(4, 1, 1), category(4, 6, 14), category(4, 0, 23), category(4, 1, 20), category(2, 7, 21), category(2, 19, 26)] == [1, 18, 19, 4, 14, 12]
assert category(4, 0, 11) is None and category(0, 0, 0) is None  # a ring, a potion


def item(i, cls, sub, inv, name, q=2, level=10):
    return ({"ID": str(i), "ClassID": str(cls), "SubclassID": str(sub), "InventoryType": str(inv)},
            {"ID": str(i), "Display_lang": name, "OverallQualityID": str(q), "RequiredLevel": str(level)})


ITEMS = [item(100, 4, 1, 1, "Cloth Hat"), item(101, 4, 2, 1, "Leather Hat", level=5), item(102, 2, 7, 13, "Sword"), item(103, 4, 1, 1, ""),
         item(104, 4, 0, 11, "Ring"), item(105, 4, 4, 1, "Plate Hat")]
TABLES = {
    "Item": [a for a, _ in ITEMS], "ItemSparse": [b for _, b in ITEMS],
    "ItemModifiedAppearance": [{"ID": str(s), "ItemAppearanceID": str(a), "ItemID": str(i), "TransmogSourceTypeEnum": str(k)} for s, a, i, k in
                               ((1, 50, 100, 4), (2, 50, 101, 3), (3, 60, 102, 9), (4, 70, 103, 2), (5, 80, 105, 2))],
    "AreaTable": [{"ID": "12", "AreaName_lang": "Elwynn Forest"}],
    "CollectableSourceInfo": [{"ID": "9", "ItemModifiedAppearanceID": "2"}],
    "CollectableSourceVendorSparse": [{"CollectableSourceInfoID": "9", "CreatureID": "7", "AreaTableID": "12"}] * 2,
}
tables = json.loads(json.dumps(make("1.60.1.1", lambda t, b: TABLES[t])))  # through JSON, as the builder reads it
assert set(tables["items"]) == {"100", "101", "102", "103", "105"} and tables["items"]["103"] == [None, None, None, 1, "cloth"] and tables["items"]["101"] == ["Leather Hat", 2, 5, 1, "leather"]
assert tables["vendors"] == {"2": [[7, "Elwynn Forest"]]}

TIP = '<div class="whtt-extra whtt-droppedby">Dropped by: Kam&#39;s Foe</div><div class="whtt-extra whtt-dropchance">Drop Chance: 2.5%</div>'
assert drop_of(TIP) == ["Kam's Foe", 2.5] and drop_of("") is None
WOW = {"100": {"i": "hat", "h": TIP}, "102": None}
# The game lists look 50 (head), 99 (unknown to the tables) and 60; look 80 isn't in its list but is collected
SAVED = {"t": 5, "n": 3, "owned": pack([2, 5, 999]), "build": "1", "list": [{"cat": 1, "ids": pack([50, 99])}, {"cat": 14, "ids": pack([60])}]}
page, npcs, wanted = build(SAVED, tables, WOW, {"7": "Bob"})
rows = {(r[1], r[0]): r for r in page["looks"]}
assert set(rows) == {(1, 50), (1, 99), (14, 60), (1, 80)} and npcs == [7], rows
hat = rows[1, 50]
assert hat[2] == 1 and [i[0] for i in hat[3]] == [101, 100], hat  # any one source gives the look; the collected item first
assert hat[3][0][5:] == ["leather", "vendor", 1, 0, [["Bob", "Elwynn Forest"]], 3, 0] and hat[3][1][6:9] == ["drop", 0, ["Kam's Foe", 2.5]], hat
assert rows[1, 99][2:] == [0, [], 3, 0] and rows[14, 60][3][0][6] is None and rows[1, 80][2] == 1
assert (page["sources"], page["unknown"], page["read"]) == (3, 1, 5), page
# An item without a public name: named by Wowhead; left out when Wowhead doesn't know it either, unless it's collected
assert wanted == {100, 101, 102, 105}, wanted
more = {**SAVED, "list": [{"cat": 1, "ids": pack([70])}]}
one = lambda s, w: next(r for r in build(s, tables, w, {})[0]["looks"] if r[0] == 70)  # noqa: E731
assert one(more, {})[3] == [] and one({**more, "owned": pack([4])}, {})[3][0][1] == "Item 103"
assert one(more, {"103": {"n": "New Hat", "q": 3, "i": "x", "h": "Requires Level 58"}})[3][0][1:5] == ["New Hat", 3, 58, "x"]
# "Hidden Hat" shows nothing in a slot: not a look, even when the game says it's collected
hide = {**tables, "items": {**tables["items"], "105": ["Hidden Hat", 1, 0, 1, None]}}
assert all(r[0] != 80 for r in build(SAVED, hide, WOW, {})[0]["looks"])
# Sides, from lines as the two addons have them (base64 of CBOR): quest 1 for Alliance races, quest 2 without races but
# started by a Horde NPC, quest 3 only in Polestar
b64 = lambda *b: __import__("base64").b64encode(bytes(b)).decode()  # noqa: E731
assert cbor(bytes([0xa2, 0x06, 0x18, 0x4d, 0x0d, 0x41, 0x41]))[0] == {6: 77, 13: b"A"} and cbor(bytes([0x82, 0x20, 0xf6]))[0] == [-1, None]
QUESTIE = ["## Title: x", "## X-Quest-1-S: " + b64(0xa2, 6, 0x18, 77, 7, 0x18, 0x30), "## X-Quest-2-2: " + b64(0x81, 0x81, 9), "## X-Quest-2-26: " + b64(0xf9, 0, 0),
           "## X-Npc-9-S: " + b64(0xa1, 13, 0x41, 0x48), "## X-Npc-7-S: " + b64(0xa1, 13, 0x41, 0x41), "## X-Npc-8-S: " + b64(0xa1, 13, 0x42, 0x41, 0x48),
           "## X-Item-105-6: " + b64(0x81, 1), "## X-Item-106-6: " + b64(0x82, 1, 2), "## X-Item-107-6: " + b64(0x81, 2), "## X-Item-108-14: " + b64(0xa1, 2, 9)]
sides = json.loads(json.dumps(make_sides(questie(QUESTIE), polestar(["3\t60 58 2 0 0 128 0|200,201|202|A quest", "3\tq6 q7"]))))
assert sides == {"quest": {"105": 1, "106": 3, "107": 2, "200": 2, "201": 2, "202": 2}, "npc": {"9": 2, "7": 1, "8": 3}, "sold": {"108": 2}, "cls": {"105": 16, "200": 128, "201": 128, "202": 128}}, sides
who = lambda item, name, kind, drop=None, sold=(): side_of(item, name, kind, drop, sold, sides)  # noqa: E731
assert [who(105, "x", 2), who(107, "x", 2), who(1, "x", 2), who(105, "x", 2, ["Mob", 1]), who(105, "x", 8), who(1, "x", 9)] == [1, 2, 3, 3, 3, 0]
assert [who(1, "x", 3, sold=[[7, None]]), who(1, "x", 3, sold=[[7, None], [9, None]]), who(1, "x", 3, sold=[[5, None]]), who(108, "x", 3), who(1, "x", 3)] == [1, 3, 3, 2, 3]
assert [who(1, n + "'s Boots", 3) for n in ("Premier Knight-Champion", "Lieutenant Commander", "Champion", "Premier High Warlord", "Sergeant", "Blood Guard", "Sergeant Major")] == [1, 1, 2, 2, 3, 2, 1]
assert who(1, "Champion's Boots", 1) == 3  # a drop with a rank's name
# Classes: a tooltip's limits the item, a quest's only when quests are the one source; quest 1 is for Priests (and a bit of no class)
LOCK = '<div class="wowhead-tooltip-item-classes">Classes: <a href="/x" class="c5">Priest</a>, <a href="/x" class="c8">Mage</a></div>'
can = lambda item, kind, drop=None, sold=(), tip="": classes_of(item, kind, drop, sold, sides, tip)  # noqa: E731
assert [can(105, 2), can(106, 2), can(105, 2, ["Mob", 1]), can(105, 2, None, [[7, None]]), can(105, 8), can(105, 9)] == [16, 1503, 1503, 1503, 1503, 16]
assert [can(1, 3, tip=LOCK), can(105, 2, tip=LOCK), can(200, 1, tip=LOCK), can(1, 2, tip="Classes")] == [144, 16, 144, 1503]
locked = {"100": {"n": "x", "h": LOCK}, "101": {"n": "x", "h": LOCK}, "105": {"n": "x", "h": LOCK}}
assert {r[0]: r[5] for r in build(SAVED, tables, locked, {}, sides)[0]["looks"]} == {50: 144, 99: 0, 60: 0, 80: 16}
assert next(r for r in build(SAVED, tables, {"100": locked["100"]}, {}, sides)[0]["looks"] if r[0] == 50)[5] == 0  # the other item is for everyone
REP = 'Requires <a href="/forever/faction=2799" class="q1">{}</a> - Exalted<'
assert [side_of(1, "x", k, None, [], sides, REP.format(n)) for k, n in ((3, "Theramore Expeditionary Force"), (9, "The Defilers"), (3, "Argent Dawn"))] == [1, 2, 3]
page = build(SAVED, tables, WOW, {}, sides)[0]
assert {r[0]: r[4] for r in page["looks"]} == {50: 3, 99: 3, 60: 3, 80: 1}, page  # look 50: an Alliance vendor, but also a drop
# No looks uploaded yet: every look with a named item, none collected
page, _, _ = build(None, tables, {}, {})
assert sorted((r[0], r[2]) for r in page["looks"]) == [(50, 0), (60, 0), (80, 0)] and page["read"] == 0, page

# The table is cut out of a save file as the game writes it, wherever it stands
SAVE = '''LootTrackerForeverDB = {
["events"] = {
{
["type"] = "login",
["name"] = "a } brace",
},
},
["looks"] = {
["list"] = {
{
["cat"] = 1,
["ids"] = {
"1e 1d",
},
},
},
["n"] = 1,
["t"] = 5,
["owned"] = {
"2",
},
},
["seq"] = 4,
}
'''
found = cut_looks(SAVE)
assert found["n"] == 1 and found["owned"] == ["2"] and found["list"][0]["cat"] == 1, found
assert cut_looks(SAVE.replace('["looks"]', '["other"]')) is None

with tempfile.TemporaryDirectory() as d:
    up, own = os.path.join(d, "approved", "Lokiy"), os.path.join(d, "transmog")
    os.makedirs(up), os.makedirs(own)
    for n, text in enumerate((SAVE.replace('"2"', '"1"'), SAVE, SAVE.replace('["looks"]', '["other"]'))):  # the newest has none
        with gzip.open(os.path.join(up, f"{n}.lua.gz"), "wt", encoding="utf-8") as f:
            f.write(text)
        os.utime(os.path.join(up, f"{n}.lua.gz"), (n + 1000, n + 1000))
    assert newest_looks(d, "Lokiy")["owned"] == ["2"] and newest_looks(d, "Nobody") is None
    with open(os.path.join(own, "tables.json"), "w", encoding="utf-8") as f:
        json.dump(tables, f)
    with open(os.path.join(d, "wowhead-details.json"), "w", encoding="utf-8") as f:
        json.dump({"item": {"100": WOW["100"]}, "npc": {}, "object": {}}, f)
    run = lambda: subprocess.run([sys.executable, os.path.join(HERE, "build_transmog.py"), d, os.path.join(d, "web")],  # noqa: E731
                                 check=True, capture_output=True, text=True).stdout.strip()
    # Look 50 is collected through item 101; 101 and the vendor still to look up, 100 is in the shared cache
    assert run() == "transmog: 1 of 2 looks, 2 lookups to do", run()
    with open(os.path.join(own, "db-wanted.json"), encoding="utf-8") as f:
        assert json.load(f) == {"item": [101], "npc": [7]}
    assert run().endswith("nothing changed")
    with open(os.path.join(d, "web", "transmog", "total.json"), encoding="utf-8") as f:
        assert json.load(f) == {"have": 1, "total": 2, "read": 5}
print("ok: ID text, categories, tables, page data, sides, classes, no upload yet, cut from a save file, the whole run")
