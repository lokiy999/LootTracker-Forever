#!/usr/bin/env python3
"""Test of build_db.py, item_stats.py and wowhead_details.py with made-up data and no network (needs rsync: run it on
the server).   python3 server/test_build_db.py"""
import json
import os
import tempfile

import build_db
import build_site
import item_stats
import wowhead_details

ME = "Lokiy-Realm"
SWORD = ('<table><tr><td><b class="q3">Test\'s Blade</b><span class="q"><br>Item Level 57</span><br>Binds when equipped<table width="100%"><tr><td>Two-Hand</td>'
         '<th><span class="q1">Sword</span></th></tr></table><table width="100%"><tr>\n<td><span>155 - 233 Damage</span></td>\n<th>Speed 3.60</th>\n</tr></table>'
         '(53.89 damage per second)<br><span>+10 Strength</span></td></tr></table><table><tr><td>Requires Level 52<br><span class="q2">Equip: Improves your chance '
         'to get a critical strike by 1.0%.</span><div class="whtt-sellprice">Sell Price: <span class="moneygold">7</span> <span class="moneycopper">24</span></div>'
         '<div class="whtt-extra whtt-droppedby">Dropped by: Someone</div></td></tr></table>')
CLOTH = '<table><tr><td><b class="q1">Linen Cloth</b></td></tr></table><table><tr><td><span class="toycolor">Crafting Reagent</span></td></tr></table>'


def ev(n, t, kind, **more):
    return {"id": f"P:{n}", "t": t, "type": kind, "uploader": ME, "wowhead": False, "zone": "Westfall", **more}


def corpse(n, t, g, *items, **more):
    return ev(n, t, "loot", src="mob", npc=5, g=g, name="Boar", items=[{"id": i, "count": c, "q": q} for i, c, q in items], **more)


def main():
    lns = item_stats.lines(SWORD)
    assert lns == ["Item Level 57", "Binds when equipped", "Two-Hand, Sword", "155 - 233 Damage, Speed 3.60", "(53.89 damage per second)", "+10 Strength",
                   "Requires Level 52", "Equip: Improves your chance to get a critical strike by 1.0%.", "Sell Price: 7g 24c"], lns
    d = item_stats.details("Test's Blade", 3, lns)
    assert d["st"] == {"speed": 3.6, "dps": 53.89, "str": 10, "crit": 1} and (d["type"], d["sl"], d["lv"], d["il"], d["b"]) == ("weapons", "Two-Hand", 52, 57, "boe"), d
    assert d["cl"] == item_stats.mask("Warrior", "Paladin", "Hunter"), d

    evs = [corpse(1, 1000, "a", (10, 1, 3), (10, 1, 3), (20, 2, 1)),  # two of one item on one corpse
           ev(2, 1002, "got", item=10, count=1, who="Lokiy"), ev(3, 1060, "got", item=10, count=1, who="Dex Forever"),
           ev(4, 1001, "got", item=20, count=2, who="Lokiy"),
           corpse(5, 2000, "b", copper=30), corpse(6, 3000, "c", (20, 1, 1)),
           ev(7, 5000, "got", item=10, count=1, who="Dex Forever"),  # another corpse nobody in the uploads opened
           ev(8, 6000, "loot", src="other", how="gather", skill=13262, items=[{"id": 30, "count": 2, "q": 1}], **{"from": 10}),
           ev(9, 6100, "loot", src="other", how="gather", skill=13262, items=[{"id": 30, "count": 1, "q": 1}], **{"from": 20}),  # wrong: cloth
           ev(10, 7000, "made", item=40, count=3, spell=1),
           ev(11, 7100, "kill", npc=6, g="d", name="Rat", by="party", zone="Duskwood"),  # killed, never looted
           ev(12, 7200, "loot", src="mob", npc=5, g="c", how="gather", skill=8613, items=[{"id": 50, "count": 1, "q": 1}]),
           # a boss: opened once with item 60; then killed with nobody opening it, 60 (proven) and 61 (assumed) from the chat
           ev(13, 20000, "boss", ok=1, encounter=9, name="Big Boss", inst="The Den", diff="40 Player"),
           ev(18, 40000, "boss", ok=1, encounter=10, name="Old Name", inst="The Den"),  # fought under another name than its unit's
           ev(14, 20005, "loot", src="mob", npc=7, g="e", name="Big Boss", inst="The Den", items=[{"id": 60, "count": 1, "q": 3}]),
           ev(15, 30000, "boss", ok=1, encounter=9, name="Big Boss", inst="The Den"),
           ev(16, 30020, "got", item=60, count=1, who="Dex Forever", inst="The Den"),
           ev(17, 30030, "got", item=61, count=1, who="Lokiy", inst="The Den")]
    build_site.QUALITY.update({60: 3, 61: 3})
    build_site.item_quality.load = lambda path: {60: 3, 61: 3}
    wow = {"item": {"10": {"n": "Test's Blade", "q": 3, "i": "inv_sword_19", "h": SWORD}, "20": {"n": "Linen Cloth", "q": 1, "i": "x", "h": CLOTH}, "30": None}, "unit": {"5": {"n": "Wild Boar", "l": ["Level 5 - 6 Beast (Elite)", "Boar"]}}}
    index, det, units, udet, wanted, places, search = build_db.build(evs, {}, wow)
    rows = {r[0]: dict(zip(index["cols"], r)) for r in index["items"]}
    r = rows[10]
    assert (r["seen"], r["people"], r["mine"], r["de"], r["first"], r["last"]) == (3, 2, 1, 1, 1000, 5000), r
    assert index["kinds"][r["top"][0]] == "Mob" and r["top"][1:4] == ["Wild Boar", 1, 3], r  # 1 of 3 corpses, not 2 of 3
    assert [s["k"] for s in det[10]["src"]] == ["Mob", "Group loot"] and det[10]["got"] == [["Dex Forever", 2, 2], ["Lokiy", 1, 1]], det[10]
    assert det[10]["gave"] == [(30, 2)] and [x[8] for x in det[10]["recs"] if x[1] == "Lokiy"] == [[{"id": 30, "count": 2}]], det[10]
    assert rows[20]["seen"] == 2 and rows[20]["de"] == 0 and not det[20]["gave"], (rows[20], det[20])
    assert rows[40]["seen"] == 0 and rows[40]["made"] == 3 and det[40]["makers"] == ["Lokiy"], rows[40]
    assert rows[30]["name"] is None and index["types"][rows[30]["type"]][0] == "unknown", rows[30]
    assert wanted == {"item": [10, 20, 30, 40, 50, 60, 61], "unit": [5, 6, 7], "object": []}, wanted

    u = {r[0]: dict(zip(units["cols"], r)) for r in units["units"]}
    assert (u[5]["name"], u[5]["lmin"], u[5]["lmax"], u[5]["type"], u[5]["rank"]) == ("Wild Boar", 5, 6, "Beast", "Elite"), u[5]
    assert (u[5]["seen"], u[5]["looted"], u[5]["drops"]) == (3, 3, [10, 20]) and [units["places"][n] for n in u[6]["places"]] == ["Duskwood"], u
    assert (u[6]["name"], u[6]["seen"], u[6]["looted"], u[6]["drops"]) == ("Rat", 1, 0, []), u[6]
    p = places["The Den"]
    assert (p["kind"], p["bosses"]) == ("Raid", [["Big Boss", 7, 2, 0, None], ["Old Name", 0, 1, 0, None]]) and [x[:4] + x[5:] for x in p["drops"]] == [
        [60, 3, 2, 2, 7], [61, 3, 1, 1, 7]], p
    assert places["Westfall"]["kind"] == "Zone" and [x[:3] for x in places["Westfall"]["drops"]][:1] == [[10, 3, 2]] and places["Westfall"]["units"] == [[5, 3, None]], places["Westfall"]
    assert search["places"] == [["Duskwood", "Zone"], ["The Den", "Raid"], ["Westfall", "Zone"]] and search["bosses"] == [["Old Name", 1]], search
    assert search["units"] == [[5, "Wild Boar", 2, 0], [6, "Rat", 0, 0], [7, "Big Boss", 1, 1]], search
    d = udet[5]
    assert [x[:4] + x[5:6] for x in d["drops"]] == [[10, 3, 1, 2, 1000], [20, 1, 2, 3, 3000]] and d["copper"] == 30, d  # two blades, one corpse
    assert d["places"] == [("Westfall", False, 3)] and d["gathered"] == [["Skinning", 1, [[50, 1, 1, 1, None]]]] and d["more"] == ["Boar"], d
    b = udet[7]
    assert (b["looted"], b["corpses"], b["boss"]["kills"]) == (2, 1, 2) and {x[0]: (x[2], x[6]) for x in b["drops"]} == {60: (2, 0), 61: (1, 1)}, b
    assert [(r[1], r[2], r[6]) for r in b["recs"]] == [(61, "Lokiy", True), (60, "Dex Forever", False), (60, None, False)], b["recs"]
    assert b["places"] == [("The Den", True, 2)] and rows[60]["top"][1:4] == ["Big Boss", 2, 2] and [s["k"] for s in det[61]["src"]] == ["Mob"], (b, rows[60])
    assert d["recsAll"] == 4 and d["recs"][0][:4] == (3000, 20, None, 1), d["recs"]
    assert [build_db.unit_facts([x]) for x in ("Level ?? Undead (Boss)", "Beast (Rare Elite)", "Level 1 Beast (Normal)", "Critter")] == [
        (0, 0, "Undead", "Boss"), (0, 0, "Beast", "Rare Elite"), (1, 1, "Beast", ""), (0, 0, "Critter", "")]
    assert build_db.unit_facts([]) == (0, 0, "", "")

    # a quest item everybody gets: one drop, three receivers
    letter = [corpse(1, 1000, "a", (70, 1, 1)), ev(2, 1003, "got", item=70, count=1, who="Lokiy"),
              *(ev(n, 1010 + n, "got", item=70, count=1, who=who, drop={"npc": 5, "g": "a", "sure": True, "copy": True}) for n, who in ((3, "Dex"), (4, "Mia")))]
    i = build_db.collect(letter, {})[0][70]
    assert len(i["recs"]) == 1 and i["recs"][0]["who"] == "Lokiy" and i["got"] == {"Lokiy": [1, 1], "Dex": [1, 1], "Mia": [1, 1]}, i
    late = [ev(1, 1000, "got", item=71, count=1, who="Dex", inst="Side B", drop={"npc": 5, "g": "a", "sure": True, "inst": "Side A"})]
    assert build_db.collect(late, {})[0][71]["recs"][0]["place"] == "Side A"

    with tempfile.TemporaryDirectory() as tmp:
        live, stage = os.path.join(tmp, "web", "data"), os.path.join(tmp, "stage")
        build_db.publish(index, det, units, udet, places, search, stage, live)
        one = os.path.join(live, "item", "10.json")
        before = os.stat(one)
        os.makedirs(os.path.join(live, "old"))
        det[20]["seen"] = 99
        build_db.publish(index, det, units, udet, places, search, stage, live)
        after = os.stat(one)
        assert (before.st_ino, before.st_mtime_ns) == (after.st_ino, after.st_mtime_ns), "an unchanged file was written again"
        with open(os.path.join(live, "item", "20.json"), encoding="utf-8") as f:
            assert json.load(f)["20"]["seen"] == 99
        assert sorted(os.listdir(live)) == ["item", "items.json", "places.json", "search.json", "unit", "units.json"] and len(os.listdir(os.path.join(live, "item"))) == build_db.FILES

        with open(os.path.join(tmp, "db-wanted.json"), "w", encoding="utf-8") as f:
            json.dump({"item": [1, 2, 3], "npc": [5]}, f)
        asked = []

        def fetch(kind, i):
            asked.append((kind, i))
            if (kind, i) == ("item", 2):
                raise OSError("no answer")
            return None if i == 3 else f"{kind} {i}"
        assert wowhead_details.run(100, tmp, fetch, 0) == "looked up 3; 1 left"
        assert wowhead_details.run(100, tmp, fetch, 0) == "looked up 0; 1 left" and asked[4:] == [("item", 2)], asked
    print("ok: item database")


if __name__ == "__main__":
    main()
