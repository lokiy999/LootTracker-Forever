"""Tests build_site.py's runs and its split of dungeons with parts (SIDES): python3 server/test_sides.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_site as b  # noqa: E402

LIVE, UNDEAD = b.SIDES[329]
LOWER, UPPER = b.SIDES[229]
GRAVE, LIBRARY, ARMORY, CATHEDRAL = b.SIDES[189]


def fight(t, enc, ok=1, inst="Stratholme", iid=329):
    return {"type": "boss", "t": t, "encounter": enc, "name": str(enc), "ok": ok, "inst": inst, "instId": iid, "uploader": "A-R"}


def loot(t, npc=1, inst="Stratholme", iid=329):
    return {"type": "loot", "src": "mob", "npc": npc, "g": f"g{t}", "t": t, "inst": inst, "instId": iid, "uploader": "A-R",
            "items": [], "copper": 1}


def kill(t):
    return {"type": "kill", "t": t, "hidden": 1, "inst": "Stratholme", "instId": 329, "uploader": "A-R"}


def sides(evs, deaths=()):
    evs.sort(key=lambda e: e["t"])
    b.split_sides(evs, list(deaths))
    return [e["inst"] for e in evs]


# one side only, trash before the first boss included; a wipe says the side too
assert sides([loot(0), fight(100, 480), fight(200, 484), loot(210)]) == [UNDEAD] * 4
assert sides([loot(0), fight(100, 480, ok=0)]) == [UNDEAD] * 2
# Magistrate Barthilas on a live run, first or last, isn't a switch
assert sides([fight(0, 482), fight(100, 472), fight(200, 478)]) == [LIVE] * 3
assert sides([fight(100, 472), fight(200, 477), fight(300, 482)]) == [LIVE] * 3
# both sides in one go (Stratholme: from the first kill after Balnazzar; else the longest pause); a death goes along
death = {"type": "death", "t": 905, "npc": 5, "inst": "Stratholme", "instId": 329}
assert sides([fight(0, 472), fight(100, 478), loot(110), kill(900), fight(1000, 480), fight(1100, 484)], [death]) == [LIVE] * 3 + [UNDEAD] * 3
assert death["inst"] == UNDEAD
brs = {"inst": "Blackrock Spire", "iid": 229}
assert sides([fight(0, 3062, **brs), fight(50, 3069, **brs), loot(60, **brs), fight(900, 267, **brs), fight(950, 275, **brs)]) == [UPPER] * 3 + [LOWER] * 2
# after Balnazzar it's the undead side from the next kill on, whatever dies there; his own loot and a run that ends stay live
assert sides([fight(0, 472), fight(100, 478), kill(100), loot(110), kill(160), fight(300, 472 + 1)]) == [LIVE] * 4 + [UNDEAD] * 2
assert sides([fight(0, 472), fight(100, 478), kill(100), loot(110)]) == [LIVE] * 4
# ... except the tier 0.5 bosses (by NPC, chest or name): live up to them
for t05 in (loot(500, 16101), dict(loot(500, None), src="object", obj=181083), dict(fight(500, 99999), name="Sothos")):
    assert sides([fight(0, 472), fight(100, 478), kill(300), dict(t05), kill(502)]) == [LIVE] * 5
    assert sides([fight(0, 472), fight(100, 478), kill(300), dict(t05), kill(600)]) == [LIVE] * 4 + [UNDEAD], t05
# ... as the game really shows them: two kills without a name, then the chat line of their chest's item
got = {"type": "got", "t": 190, "item": 22327, "who": "B", "inst": "Stratholme", "instId": 329, "uploader": "A-R"}
assert sides([fight(0, 472), fight(100, 478), kill(135), kill(165), dict(got), kill(198)]) == [LIVE] * 5 + [UNDEAD]
assert sides([fight(0, 472), fight(100, 478), kill(135), dict(got, item=13360), kill(198)]) == [LIVE] * 2 + [UNDEAD] * 3
# Balnazzar's corpse opened after the next kill is still his
assert sides([fight(0, 472), fight(100, 478), kill(124), loot(154, 10812), kill(198)]) == [LIVE] * 4 + [UNDEAD]
# Scarlet Monastery: every wing, also the one with a single boss
sm = {"inst": "Scarlet Monastery", "iid": 189}
assert sides([fight(0, 444, **sm), fight(100, 2779, **sm), loot(110, **sm), loot(400, **sm), fight(500, 446, **sm), fight(600, 447, **sm),
              fight(900, 448, **sm)]) == [GRAVE] * 3 + [LIBRARY] * 3 + [ARMORY]
assert sides([fight(0, 448, **sm), fight(500, 449, **sm), fight(600, 450, **sm)]) == [ARMORY] + [CATHEDRAL] * 2


# a boss that dies again is a new run, from the longest pause between the two kills
def runs(*evs):
    return [(a, z) for a, z, _ in b.count_runs(sorted(evs, key=lambda e: e["t"]))["X"]]


x = {"inst": "X", "iid": 1}
assert runs(loot(0, **x), fight(100, 1, **x), fight(200, 2, **x), loot(210, **x), loot(500, **x), fight(600, 1, **x)) == [(0, 210), (500, 600)]
# a boss between them that dies only once goes with the longest pause; one the new run kills too was the old run's
assert runs(fight(0, 1, **x), loot(10, **x), fight(500, 3, **x), fight(600, 1, **x)) == [(0, 10), (500, 600)]
assert runs(fight(0, 1, **x), loot(10, **x), fight(500, 3, **x), loot(700, **x), fight(710, 1, **x), fight(900, 3, **x)) == [(0, 500), (700, 900)]
# no known boss: the dungeon's own name; other instances aren't touched
assert sides([loot(0), fight(10, 99999)]) == ["Stratholme"] * 2
assert sides([fight(0, 472, inst="Uldaman", iid=70)]) == ["Uldaman"]
# the site: a boss killed on the other side's run is listed under its own side, unless that side was never run
d = b.build([fight(0, 482), fight(100, 472), fight(200, 477), fight(9000, 480), fight(9100, 484)])
inst = {i["name"]: i for i in d["instances"]}
assert {n: (i["runs"], len(i["bosses"])) for n, i in inst.items()} == {LIVE: (1, 2), UNDEAD: (1, 3)}, inst
d = b.build([fight(0, 482), fight(100, 472), fight(200, 478)])
assert [(i["name"], len(i["bosses"])) for i in d["instances"]] == [(LIVE, 3)], d["instances"]
print("ok: runs, dungeons with parts")
