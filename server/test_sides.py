"""Tests build_site.py's split of two-sided dungeons (SIDES): python3 server/test_sides.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_site as b  # noqa: E402

LIVE, UNDEAD = b.SIDES[329]
LOWER, UPPER = b.SIDES[229]


def fight(t, enc, ok=1, inst="Stratholme", iid=329):
    return {"type": "boss", "t": t, "encounter": enc, "name": str(enc), "ok": ok, "inst": inst, "instId": iid, "uploader": "A-R"}


def loot(t, npc=1, inst="Stratholme", iid=329):
    return {"type": "loot", "src": "mob", "npc": npc, "g": f"g{t}", "t": t, "inst": inst, "instId": iid, "uploader": "A-R",
            "items": [], "copper": 1}


def sides(evs, deaths=()):
    evs.sort(key=lambda e: e["t"])
    b.split_sides(evs, list(deaths))
    return [e["inst"] for e in evs]


# one side only, trash before the first boss included; a wipe says the side too
assert sides([loot(0), fight(100, 480), fight(200, 484), loot(210)]) == [UNDEAD] * 4
assert sides([loot(0), fight(100, 480, ok=0)]) == [UNDEAD] * 2
# Magistrate Barthilas on a live run, first or last, isn't a switch
assert sides([fight(0, 482), fight(100, 472), fight(200, 478)]) == [LIVE] * 3
assert sides([fight(100, 472), fight(200, 478), fight(300, 482)]) == [LIVE] * 3
# both sides in one go: cut at the longest pause, so the way there belongs to the second side; a death goes along
death = {"type": "death", "t": 905, "npc": 5, "inst": "Stratholme", "instId": 329}
assert sides([fight(0, 472), fight(100, 478), loot(110), loot(900), fight(1000, 480), fight(1100, 484)], [death]) == [LIVE] * 3 + [UNDEAD] * 3
assert death["inst"] == UNDEAD
brs = {"inst": "Blackrock Spire", "iid": 229}
assert sides([fight(0, 3062, **brs), fight(50, 3069, **brs), loot(60, **brs), fight(900, 267, **brs), fight(950, 275, **brs)]) == [UPPER] * 3 + [LOWER] * 2
# no known boss: the dungeon's own name; other instances aren't touched
assert sides([loot(0), fight(10, 99999)]) == ["Stratholme"] * 2
assert sides([fight(0, 472, inst="Uldaman", iid=70)]) == ["Uldaman"]
# the site: a boss killed on the other side's run is listed under its own side, unless that side was never run
d = b.build([fight(0, 482), fight(100, 472), fight(200, 478), fight(9000, 480), fight(9100, 484)])
inst = {i["name"]: i for i in d["instances"]}
assert {n: (i["runs"], len(i["bosses"])) for n, i in inst.items()} == {LIVE: (1, 2), UNDEAD: (1, 3)}, inst
d = b.build([fight(0, 482), fight(100, 472), fight(200, 478)])
assert [(i["name"], len(i["bosses"])) for i in d["instances"]] == [(LIVE, 3)], d["instances"]
print("ok: two-sided dungeons")
