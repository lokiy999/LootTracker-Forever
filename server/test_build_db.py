#!/usr/bin/env python3
"""Test of build_db.py, item_stats.py and wowhead_details.py with made-up data and no network (needs rsync: run it on
the server).   python3 server/test_build_db.py"""
import json
import os
import tempfile

import build_db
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
           corpse(5, 2000, "b"), corpse(6, 3000, "c", (20, 1, 1)),
           ev(7, 5000, "got", item=10, count=1, who="Dex Forever"),  # another corpse nobody in the uploads opened
           ev(8, 6000, "loot", src="other", how="gather", skill=13262, items=[{"id": 30, "count": 2, "q": 1}], **{"from": 10}),
           ev(9, 6100, "loot", src="other", how="gather", skill=13262, items=[{"id": 30, "count": 1, "q": 1}], **{"from": 20}),  # wrong: cloth
           ev(10, 7000, "made", item=40, count=3, spell=1)]
    wow = {"item": {"10": {"n": "Test's Blade", "q": 3, "i": "inv_sword_19", "h": SWORD}, "20": {"n": "Linen Cloth", "q": 1, "i": "x", "h": CLOTH}, "30": None}, "npc": {"5": "Wild Boar"}}
    index, det, wanted = build_db.build(evs, {}, wow)
    rows = {r[0]: dict(zip(index["cols"], r)) for r in index["items"]}
    r = rows[10]
    assert (r["seen"], r["people"], r["mine"], r["de"], r["first"], r["last"]) == (3, 2, 1, 1, 1000, 5000), r
    assert index["kinds"][r["top"][0]] == "Mob" and r["top"][1:4] == ["Wild Boar", 1, 3], r  # 1 of 3 corpses, not 2 of 3
    assert [s["k"] for s in det[10]["src"]] == ["Mob", "Group loot"] and det[10]["got"] == [["Dex Forever", 2, 2], ["Lokiy", 1, 1]], det[10]
    assert det[10]["gave"] == [(30, 2)] and [x[8] for x in det[10]["recs"] if x[1] == "Lokiy"] == [[{"id": 30, "count": 2}]], det[10]
    assert rows[20]["seen"] == 2 and rows[20]["de"] == 0 and not det[20]["gave"], (rows[20], det[20])
    assert rows[40]["seen"] == 0 and rows[40]["made"] == 3 and det[40]["makers"] == ["Lokiy"], rows[40]
    assert rows[30]["name"] is None and index["types"][rows[30]["type"]][0] == "unknown", rows[30]
    assert wanted == {"item": [10, 20, 30, 40], "npc": [5], "object": []}, wanted

    with tempfile.TemporaryDirectory() as tmp:
        live, stage = os.path.join(tmp, "web", "data"), os.path.join(tmp, "stage")
        build_db.publish(index, det, stage, live)
        one = os.path.join(live, "item", "10.json")
        before = os.stat(one)
        os.makedirs(os.path.join(live, "old"))
        det[20]["seen"] = 99
        build_db.publish(index, det, stage, live)
        after = os.stat(one)
        assert (before.st_ino, before.st_mtime_ns) == (after.st_ino, after.st_mtime_ns), "an unchanged file was written again"
        with open(os.path.join(live, "item", "20.json"), encoding="utf-8") as f:
            assert json.load(f)["20"]["seen"] == 99
        assert sorted(os.listdir(live)) == ["item", "items.json"] and len(os.listdir(os.path.join(live, "item"))) == build_db.FILES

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
