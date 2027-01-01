#!/usr/bin/env python3
"""handed_out.py: boss items handed out before the uploader opened the corpse, and what build_site.py counts for them.

    python3 test_handed_out.py
"""
import json
import os
import sys
import tempfile

sys.argv = sys.argv[:1]  # build_site.py reads its own paths from the command line
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_site  # noqa: E402

GAN, RAT, TRASH, TWIN1, TWIN2, DATH = 1, 2, 3, 4, 5, 6  # creatures
HELM, COIF, TRASHBLUE, CLOTH, REAGENT, SWORD, NEWTWIN, RATBLUE, GREEN, UNKNOWN = range(101, 111)  # items
LETTER, KEY, GEAR, CORES = 201, 202, 203, 204
Q = {HELM: 3, COIF: 3, TRASHBLUE: 3, CLOTH: 1, REAGENT: 2, SWORD: 3, NEWTWIN: 3, RATBLUE: 3, GREEN: 2}
n = 0


def ev(t, kind, by="A", **kw):
    global n
    n += 1
    return {"id": f"P-{by}:{n}", "uploader": f"{by}-R", "t": t, "type": kind, "inst": "D", "instId": 9, "wowhead": False, **kw}


def boss(t, name, enc, **kw):
    return ev(t, "boss", ok=1, name=name, encounter=enc, **kw)


def corpse(t, npc, *items, **kw):
    return ev(t, "loot", src="mob", npc=npc, g=f"g{t}", items=[{"id": i, "count": 1, "q": Q.get(i)} for i in items], **kw)


def got(t, item, who="Bob", **kw):
    return ev(t, "got", item=item, who=who, **kw)


def gandling(t, *items, **kw):
    return [boss(t, "Gandling", 10, **kw), corpse(t + 60, GAN, *items, **kw)]


def run(*evs):
    evs = sorted(evs, key=lambda e: e["t"])
    d = build_site.build(evs)
    return evs, d, {m["id"]: m for m in d["mobs"]}


def drop(e):
    d = e.get("drop")
    return d and (d["npc"], d["sure"])


def times(m, item):
    return next(((x["times"], x["count"], x.get("assumed", 0)) for x in m["drops"] if x["id"] == item), None)


with tempfile.TemporaryDirectory() as tmp:
    build_site.DATA = tmp
    with open(os.path.join(tmp, "item-names.json"), "w") as f:
        json.dump({str(i): ["x", q, 1] for i, q in Q.items()}, f)
    with open(os.path.join(tmp, "wowhead-details.json"), "w") as f:
        json.dump({"npc": {str(GAN): "Gandling", str(RAT): "Rattlegore", str(TRASH): "Ghoul"},
                   "item": {str(REAGENT): {"h": "<table><tr><td><b>x</b><br>Crafting Reagent</td></tr></table>"}}}, f)

    known = gandling(1000, HELM)  # an opened corpse proves the helm
    # handed out before opening: proven for the helm, assumed for the coif; the corpse's own id, so one kill
    a, b = got(5020, HELM), got(5021, COIF)
    _, d, m = run(*known, *gandling(5000), a, b)
    assert (drop(a), drop(b)) == ((GAN, True), (GAN, False)), (a, b)
    assert a["drop"]["g"] == "g5060", a
    assert (m[GAN]["kills"], times(m[GAN], HELM), times(m[GAN], COIF)) == (2, (2, 2, 0), (1, 1, 1)), m[GAN]
    ins = d["instances"][0]
    assert {x["id"]: (x["times"], x["npc"]) for x in ins["drops"]} == {HELM: (2, GAN), COIF: (1, GAN)}, ins["drops"]
    assert next(i for i in d["items"] if i["id"] == COIF)["mobs"] == [{"id": GAN, "name": "Gandling", "times": 1, "kills": 2}], d["items"]

    # the item is in the opened corpse: the line is that drop, not another one
    a = got(5070, HELM)
    _, _, m = run(*known, *gandling(5000, HELM), a)
    assert drop(a) is None and times(m[GAN], HELM) == (2, 2, 0), m[GAN]

    # nobody opened the corpse: the kill counts, so the drop can't pass 100%; not long after, nor before the kill
    a, late, early = got(5020, HELM), got(5300, COIF), got(4990, COIF)
    _, _, m = run(*known, boss(5000, "Gandling", 10), a, late, early)
    assert (drop(a), drop(late), drop(early)) == ((GAN, True), None, None) and a["drop"]["g"].startswith("P-A:"), (a, late, early)
    assert (m[GAN]["kills"], m[GAN]["corpses"], times(m[GAN], HELM)) == (2, 1, (2, 2, 0)), m[GAN]

    # handed out after the corpse was opened without it: from something else
    a = got(5100, COIF)
    run(*known, *gandling(5000), a)
    assert drop(a) is None, a

    # grey and white, a material and an item of unknown quality are never assumed
    es = [got(5010, CLOTH), got(5011, REAGENT), got(5012, UNKNOWN)]
    run(*known, *gandling(5000), *es)
    assert [drop(e) for e in es] == [None, (None, False), None], es

    # an item only a chest gives (Jarien and Sothos's, right after an unopened Balnazzar) is the dungeon's, never the boss's
    a = got(5100, 22334)
    with open(os.path.join(tmp, "quality.json"), "w") as f:
        json.dump({"22334": 3}, f)
    _, d, m = run(*known, boss(5000, "Gandling", 10), a)
    assert build_site.qualities([])[22334] == 3 and drop(a) == (None, True) and times(m[GAN], 22334) is None, a
    assert [(x["times"], x["npc"]) for x in d["instances"][0]["drops"] if x["id"] == 22334] == [(1, None)], d["instances"]

    # only trash has held it: the dungeon's, and not the boss's; opened later with the trash corpse in hand: the trash's
    a = got(5010, TRASHBLUE)
    _, d, m = run(*known, corpse(900, TRASH, TRASHBLUE), *gandling(5000), a)
    assert drop(a) == (None, False) and times(m[GAN], TRASHBLUE) is None and times(m[TRASH], TRASHBLUE) == (1, 1, 0), (a, m)
    assert next(x for x in d["instances"][0]["drops"] if x["id"] == TRASHBLUE)["times"] == 2
    a = got(5010, TRASHBLUE)
    _, _, m = run(*known, corpse(900, TRASH, TRASHBLUE), *gandling(5000), corpse(5015, TRASH), a)
    assert drop(a) == (TRASH, True) and times(m[TRASH], TRASHBLUE) == (2, 2, 0), (a, m)

    # only an earlier boss of this run has held it: that boss's
    a = got(5010, RATBLUE)
    _, _, m = run(boss(900, "Rattlegore", 11), corpse(910, RAT, RATBLUE), boss(4000, "Rattlegore", 11), corpse(4010, RAT), *gandling(5000), a)
    assert drop(a) == (RAT, True) and times(m[RAT], RATBLUE) == (2, 2, 0) and times(m[GAN], RATBLUE) is None, (a, m)

    # two bosses at once: proof decides, without it nobody's
    a, b = got(5030, HELM), got(5031, COIF)
    run(*known, boss(900, "Rattlegore", 11), corpse(910, RAT), boss(4990, "Rattlegore", 11), boss(5000, "Gandling", 10), a, b)
    assert (drop(a), drop(b)) == ((GAN, True), (None, False)), (a, b)

    # an assumption is no proof, and a corpse that shows another source corrects it
    a, b = got(5020, SWORD), got(9020, SWORD)
    _, _, m = run(*known, *gandling(5000), *gandling(9000), a, b)
    assert drop(a) == drop(b) == (GAN, False) and times(m[GAN], SWORD) == (2, 2, 2), (a, b)
    run(*known, *gandling(5000), *gandling(9000), a, b, corpse(20000, TRASH, SWORD))
    assert drop(a) == drop(b) == (None, False), (a, b)

    # an encounter named after nobody is learned from two kills on; a fight against two bosses has no single answer
    a = got(5010, SWORD)
    _, _, m = run(boss(1000, "Balnazzar", 12), corpse(1005, DATH), boss(5000, "Balnazzar", 12), corpse(5020, DATH), a)
    assert drop(a) == (DATH, False), a
    a, b = got(5010, NEWTWIN), got(5011, HELM)
    twins = [boss(1000, "Twins", 13), corpse(1005, TWIN1, HELM), corpse(1006, TWIN2), boss(5000, "Twins", 13), corpse(5020, TWIN1), corpse(5021, TWIN2)]
    run(*twins, a, b)
    assert (drop(a), drop(b)) == ((None, False), (TWIN1, True)), (a, b)

    # two uploaders in one group: one kill, one line
    a, b = got(5020, HELM), got(5021, HELM, by="B")
    _, _, m = run(*known, boss(5000, "Gandling", 10), boss(5001, "Gandling", 10, by="B"), a, b)
    assert [drop(a), drop(b)] == [(GAN, True), None] and (m[GAN]["kills"], times(m[GAN], HELM)) == (2, (2, 2, 0)), m[GAN]

    # two of an item from one corpse: one kill that dropped it
    _, _, m = run(*known, *gandling(5000), got(5020, HELM), got(5021, HELM, who="Ann"))
    assert times(m[GAN], HELM) == (2, 3, 0), m[GAN]
    # a quest item everybody gets their own copy of: one drop, whoever takes it when
    with open(os.path.join(tmp, "wowhead-details.json"), "w") as f:
        quest = "<table><tr><td><b>x</b><br>%s<br>%s</td></tr></table>"
        json.dump({"npc": {str(GAN): "Gandling", str(TRASH): "Ghoul"},
                   "item": {str(LETTER): {"h": quest % ("Quest Item", "Unique")}, str(KEY): {"h": quest % ("This Item Begins a Quest", "Unique")},
                            str(GEAR): {"h": quest % ("Unique", "Trinket")}, str(CORES): {"h": quest % ("Quest Item", "Unique (6)")}}}, f)
    with open(os.path.join(tmp, "item-names.json"), "w") as f:
        json.dump({str(i): ["x", q, 1] for i, q in {**Q, LETTER: 3, KEY: 1, GEAR: 3, CORES: 3}.items()}, f)
    es = [got(5020, LETTER), got(5061, LETTER, who="A"), got(5090, LETTER, who="Ann"), got(5400, LETTER, who="Cid")]
    _, d, m = run(*known, *gandling(5000, LETTER), *es)
    assert times(m[GAN], LETTER) == (1, 1, 0), m[GAN]
    assert [(e.get("drop") or {}).get("copy") for e in es] == [True, None, True, True], es  # one is the window's own
    assert all(e["drop"]["npc"] == GAN and e["drop"]["g"] == "g5060" for e in es if e.get("drop")), es
    assert next(x for x in d["instances"][0]["drops"] if x["id"] == LETTER)["count"] == 1
    # nobody opened the corpse: the first line is the drop, the others its copies; the next kill is a new drop
    es = [got(5020, LETTER), got(5021, LETTER, who="Ann"), got(9020, LETTER), got(9022, LETTER, who="Ann")]
    _, _, m = run(*known, boss(5000, "Gandling", 10), boss(9000, "Gandling", 10), *es)
    assert times(m[GAN], LETTER) == (2, 2, 2) and [bool(e["drop"].get("copy")) for e in es] == [False, True, False, True], (es, m[GAN])
    assert es[1]["drop"]["npc"] == GAN and es[1]["drop"]["g"] == es[0]["drop"]["g"], es
    # the uploader has it already, so their window shows none: another player's copy, taken later, is the drop
    es = [got(5100, LETTER), got(5130, LETTER, who="Ann"), got(5100, GEAR)]
    _, _, m = run(*gandling(1000, LETTER, GEAR), *gandling(5000), *es)
    assert times(m[GAN], LETTER) == (2, 2, 0) and times(m[GAN], GEAR) == (1, 1, 0) and es[1]["drop"]["copy"], (es, m[GAN])
    # taken when the group was already on the dungeon's other side: the boss's side
    e = got(5100, LETTER, inst="D (Undead)")
    _, d, m = run(*gandling(1000, LETTER), *gandling(5000), e)
    assert drop(e) == (GAN, True) and e["drop"]["inst"] == "D" and times(m[GAN], LETTER) == (2, 2, 0), e
    assert [(i["name"], i["runs"]) for i in d["instances"] if i["drops"]] == [("D", 2)], d["instances"]
    # a white one is never placed, but its copies are still copies; outside a dungeon too
    es = [got(5020, KEY), got(5021, KEY, who="Ann")]
    run(*known, boss(5000, "Gandling", 10), *es)
    assert es[0].get("drop") is None and es[1]["drop"]["copy"] and es[1]["drop"]["npc"] is None, es
    es = [corpse(5000, TRASH, KEY, inst=None, zone="Z"), got(5001, KEY, who="A", inst=None), got(5002, KEY, who="Ann", inst=None)]
    _, _, m = run(*known, *es)
    assert es[1].get("drop") is None and es[2]["drop"]["copy"] and times(m[TRASH], KEY) == (1, 1, 0), es
    # a unique trinket, and a quest item you can hold six of: two players, two drops
    es = [got(5020, GEAR), got(5021, GEAR, who="Ann"), got(5022, CORES), got(5023, CORES, who="Ann")]
    _, _, m = run(*known, *gandling(5000), *es)
    assert times(m[GAN], GEAR)[1] == times(m[GAN], CORES)[1] == 2 and not any(e["drop"].get("copy") for e in es), (es, m[GAN])
    # two uploaders who each opened the corpse: one drop; of gear in the same case nothing changes
    twice = [corpse(5060, GAN, LETTER, GEAR), {**corpse(5065, GAN, LETTER, GEAR, by="B"), "g": "g5060"}]
    _, _, m = run(*known, boss(5000, "Gandling", 10), *twice)
    assert times(m[GAN], LETTER) == (1, 1, 0) and times(m[GAN], GEAR) == (1, 2, 0), m[GAN]
print("ok: handed-out boss items: proven, assumed, unopened, other sources, two bosses, learned names, two uploaders, quest copies")
