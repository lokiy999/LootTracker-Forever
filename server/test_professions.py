#!/usr/bin/env python3
"""collection/build.py: recipes, levels and cooldowns from TSM, Tradebook and LootTracker Forever together.

    python3 test_professions.py
"""
import gzip
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "collection"))
import build as coll  # noqa: E402

T = 1795000000
DAY = 86400
MOONCLOTH, WOLF, BOILED, ROASTED, NAMELESS = 18560, 2538, 6499, 2540, 99999901  # the last is no recipe


def upload(folder, n, chars, extra=""):
    """chars: {name: (lists {profession: (t, skill, max, [spells])}, crafts [(t, spell)])}"""
    lua = lambda ids: ", ".join(map(str, ids))  # noqa: E731
    snaps = "".join(f'["P-{c}"] = {{ t = {T}, recipes = {{ ' + "".join(
        f'["{p}"] = {{ skill = {s}, max = {m}, t = {t}, known = {{ {lua(k)} }} }}, ' for p, (t, s, m, k) in lists.items()) + "} },\n"
        for c, (lists, _) in chars.items())
    events = "".join(f'{{ type = "made", id = "P-{c}:{t}", t = {t}, spell = {sp}, item = 1, count = 1 }},\n'
                     for c, (_, crafts) in chars.items() for t, sp in crafts)
    names = "".join(f'["P-{c}"] = {{ player = "{c}", realm = "R", class = "MAGE", faction = "Horde" }}, ' for c in chars)
    os.makedirs(folder, exist_ok=True)
    with gzip.open(os.path.join(folder, f"{T + n}-aaaa.lua.gz"), "wt", encoding="utf-8") as f:
        f.write(f"LootTrackerForeverDB = {{ {extra} chars = {{ {names} }}, collection = {{ {snaps} }}, events = {{ {events} }} }}\n")


def tradebook(folder, stamp, saved, recipes, ready, rank=100):
    with open(os.path.join(folder, f"tradebook-{stamp}.lua"), "w", encoding="utf-8") as f:
        f.write(f'''TradebookDB = {{ version = 5, characters = {{ ["Ann-Other"] = {{ name = "Ann", second = "Other", lastSeen = {saved},
            professions = {{ [185] = {{ name = "Cooking", rank = {rank}, max = 150, recipes = {{ {", ".join(f"[{r}] = 1" for r in recipes)} }} }} }},
            cooldowns = {{ r18560 = {{ id = 18560, at = {ready} }} }} }} }}, recipes = {{ [18560] = {{ n = "Mooncloth" }} }} }}''')


def run(tmp):
    d = coll.build(os.path.join(tmp, "up"), os.path.join(tmp, "out.json"), os.path.join(tmp, "items.json"), os.path.join(tmp, "ok"), fetch=False)
    return {c["name"]: c for c in d["characters"]}


def prof(c, name):
    p = next(p for p in c["professions"] if p["name"] == name)
    return p["level"], p["max"], {r["spell"]: r["firstSeen"] for r in p["recipes"]}


assert [coll.seconds(x) for x in ("3.96 days", "23 hours", "1 hour", "10 minutes", None, "soon")] == [3.96 * DAY, 82800, 3600, 600, None, None]
with tempfile.TemporaryDirectory() as tmp:
    up, ok = os.path.join(tmp, "up"), os.path.join(tmp, "ok", "Ann")
    os.makedirs(up)
    # Tradebook alone, its cooldown saved 2^32 milliseconds late
    tradebook(up, "2026-11-19-000000", T, [WOLF, BOILED], int(T + DAY + coll.WRAP))
    c = run(tmp)["Ann Other"]
    assert prof(c, "Cooking") == (100, 150, {WOLF: None, BOILED: None}), c
    assert len(c["cooldowns"]) == 1 and abs(c["cooldowns"][0]["ready"] - (T + DAY)) <= 1, c["cooldowns"]
    assert c["cooldownsRead"] == T

    # The addon: a recipe it has and Tradebook hasn't is new (both lists are complete), one only Tradebook has stays; the
    # higher level counts; a spell without a name is left out; a later craft moves the cooldown; a second character
    upload(ok, 1, {"Ann": ({"Cooking": (T + 5 * DAY, 90, 150, [WOLF, ROASTED, NAMELESS])}, [(T + 3 * DAY, MOONCLOTH), (T + 2 * DAY, MOONCLOTH), (T + 6 * DAY, WOLF)]),
                   "Dee": ({"Cooking": (T + DAY, 11, 75, [WOLF]), "Mining": (T + DAY, 3, 75, [NAMELESS])}, [])})
    cs = run(tmp)
    assert sorted(cs) == ["Ann Other", "Dee"], sorted(cs)
    c = cs["Ann Other"]
    assert prof(c, "Cooking") == (100, 150, {WOLF: None, BOILED: None, ROASTED: coll.day(T + 5 * DAY)}), c["professions"]
    assert all(r["name"] for p in c["professions"] for r in p["recipes"] if r["spell"] == ROASTED), c["professions"]
    assert c["cooldowns"] == [{"spell": MOONCLOTH, "name": "Mooncloth", "ready": int(T + 3 * DAY + 3.96 * DAY)}], c["cooldowns"]
    assert c["cooldownsRead"] == T + 6 * DAY
    assert prof(cs["Dee"], "Cooking") == (11, 75, {WOLF: None}) and prof(cs["Dee"], "Mining") == (3, 75, {}), cs["Dee"]
    assert (cs["Dee"]["class"], cs["Dee"]["faction"], cs["Dee"]["cooldowns"]) == ("MAGE", "Horde", []), cs["Dee"]

    # A later upload: the date a recipe was first seen stays, the level goes up; Wowhead's files have none of this; a
    # broken file is skipped. Files already read aren't read again
    upload(ok, 2, {"Ann": ({"Cooking": (T + 9 * DAY, 120, 150, [WOLF, ROASTED])}, [])})
    upload(ok, 3, {"Bob": ({"Cooking": (T, 1, 75, [WOLF])}, [])}, extra='via = "wowhead",')
    with open(os.path.join(ok, f"{T + 4}-bbbb.lua.gz"), "wb") as f:
        f.write(b"not gzip")
    read, real = [], coll.read_profession_file
    coll.read_profession_file = lambda p: read.append(os.path.basename(p)) or real(p)
    cs = run(tmp)
    assert sorted(cs) == ["Ann Other", "Dee"] and read == [f"{T + n}-{x}.lua.gz" for n, x in ((2, "aaaa"), (3, "aaaa"), (4, "bbbb"))], (sorted(cs), read)
    assert prof(cs["Ann Other"], "Cooking") == (120, 150, {WOLF: None, BOILED: None, ROASTED: coll.day(T + 5 * DAY)}), cs["Ann Other"]
    read.clear()
    again = run(tmp)
    assert again == cs and read == [f"{T + 4}-bbbb.lua.gz"], read  # only the broken one is tried again
    with open(os.path.join(tmp, "addon-professions.json"), encoding="utf-8") as f:
        assert json.load(f)["form"] == coll.READ_FORM

    # Two characters with one first name: the addon's can't be told apart, so neither gets it
    with open(os.path.join(up, "tsm-2026-11-20-000000.lua"), "w", encoding="utf-8") as f:
        f.write('TradeSkillMasterDB = { ["s@Ann Third - Horde - R@internalData@classKey"] = "MAGE" }\n')
    cs = run(tmp)
    assert sorted(cs) == ["Ann Other", "Ann Third", "Dee"], sorted(cs)
    assert ROASTED not in prof(cs["Ann Other"], "Cooking")[2] and not cs["Ann Third"]["professions"], cs
print("ok: recipes, levels and cooldowns from three sources, kept answers, late Tradebook times")
