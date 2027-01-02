#!/usr/bin/env python3
"""End-to-end test of the upload service with made-up files, in a throwaway data folder on a test port:
upload, refusals, review, approve, duplicate events, site build.   python3 server/test_flow.py [out.json]"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8799
NOW = int(time.time()) - 3600


def save(player="Tester", start=1, extra=""):
    def ev(n, body):
        body = body.replace("{player}", player)
        return f'{{ id = "Player-1-{player}:{n}", t = {NOW + n}, zone = "Elwynn Forest", map = 37, {body} }},'
    events = "\n".join([
        ev(start, 'type = "loot", src = "mob", npc = 448, name = "Hogger", copper = 120, g = "A1{player}", items = { { id = 2589, count = 2, q = 1 }, { id = 1234, count = 1, q = 3 } }'),
        ev(start + 1, 'type = "loot", src = "mob", npc = 448, copper = 80, g = "A2{player}", items = { { id = 2589, count = 1, q = 1 } }'),
        ev(start + 2, 'type = "loot", src = "object", obj = 1731, items = { { id = 999, count = 1, q = 2 } }'),
        ev(start + 3, 'type = "boss", encounter = 7, name = "VanCleef", inst = "Deadmines", size = 5, ok = 1, secs = 95'),
        ev(start + 4, 'type = "boss", encounter = 7, name = "VanCleef", inst = "Deadmines", size = 5, ok = 0, secs = 40'),
        ev(start + 5, 'type = "got", item = 1234, count = 1, who = "Bob"'),
        # looted already (not a second kill); empty and ours (counts); someone else's tag, a group kill, loot left, unknown (none)
        ev(start + 6, 'type = "kill", npc = 448, g = "A1{player}", by = "me", tap = 1, xp = 1'),
        ev(start + 7, 'type = "kill", npc = 448, g = "B{player}", by = "me", tap = 1'),
        ev(start + 8, 'type = "kill", npc = 448, g = "B3", by = "me", tap = 0'),
        ev(start + 9, 'type = "kill", npc = 448, g = "B4", by = "party", grp = 2, tap = 1, xp = 1'),
        ev(start + 10, 'type = "kill", npc = 448, g = "B5", by = "me", tap = 1, left = 1'),
        ev(start + 11, 'type = "kill", npc = 448, g = "B6", by = "me"'),
        ev(start + 12, 'type = "kill", hidden = 1, grp = 5, inst = "Ragefire Chasm"'),
    ])
    return f'''LootTrackerForeverDB = {{
["format"] = 1, ["game"] = "forever", ["realm"] = "Testrealm", ["player"] = "{player}", ["guid"] = "Player-1-{player}", ["addon"] = "0.2.0",
["faction"] = "Alliance", ["class"] = "MAGE", ["seq"] = 9, ["session"] = 1, ["interface"] = 16001,
["settings"] = {{}}, ["stats"] = {{ corpses = 2, items = 3, copper = 200 }}, {extra}
["events"] = {{ {events} }},
}}
'''.encode()


# The addon's collection snapshot as the game writes it (docs/FORMAT.md): First Aid from the profession journal (known
# and unknown), Cooking from the old window (known only)
COLLECTION = f'''["collection"] = {{ ["Player-1-Tester"] = {{ t = {NOW + 50},
  mounts = {{ {{ id = 6, spell = 458, name = "Brown Horse" }}, {{ id = 8, spell = 470 }} }},
  pets = {{ {{ species = 40, npc = 7385, name = "Cat", n = 2 }} }},
  worn = {{ {{ slot = 16, id = 1234, q = 3 }}, {{ slot = 5, id = 2589, q = 1 }}, {{ slot = 1, id = 16900, q = 4 }} }},
  recipes = {{ ["First Aid"] = {{ skill = 80, max = 150, t = {NOW + 50}, known = {{ 3275 }},
                 unknown = {{ {{ id = 3276, name = "Heavy Linen Bandage" }}, {{ id = 7928, name = "Silk Bandage" }} }} }},
               ["Cooking"] = {{ skill = 10, max = 75, t = {NOW + 40}, known = {{ 2538 }} }} }},
  transmog = {{ {{ cat = 1, name = "Head", have = 12, total = 300 }}, {{ cat = 2, name = "Shoulder", have = 0, total = 250 }} }},
}} }},'''


# The account's looks (0.8.0): sources 10, 11 and 46 collected; the game lists looks 5 and 6 for heads
LOOKS = f'''["looks"] = {{ t = {NOW + 50}, n = 3, owned = {{ "a 1 z" }}, build = "71619", list = {{ {{ cat = 1, ids = {{ "5 1" }} }} }} }},'''


def collection_page(data):
    """Blues and epics are bind on equip only. collection/build.py reads the snapshot from the uploader's newest approved
    upload that has one (the Wowhead files approved after it have none); TSM's Silk Bandage, learned since, isn't missing."""
    sys.path.insert(0, os.path.join(HERE, "..", "collection"))
    import build as coll
    tsm = os.path.join(data, "tsm")
    os.makedirs(tsm)
    with open(os.path.join(tsm, "tsm-2026-11-24-120000.lua"), "w", encoding="utf-8") as f:
        f.write('TradeSkillMasterDB = { ["s@Tester - Alliance - Testrealm@internalData@classKey"] = "MAGE",\n'
                '["s@Tester - Alliance - Testrealm@internalData@bagQuantity"] = { ["i:1234"] = 1, ["i:9588"] = 1 },\n'
                '["f@Alliance - Testrealm@internalData@crafts"] = { ["c:7928"] = { name = "Silk Bandage", profession = "First Aid",'
                ' itemString = "i:6450", players = { Tester = true } } } }\n')
    # Tradebook: what its first file has for a profession was known before; a recipe new in a later one gets its date
    for stamp, saved, more in (("2026-11-24-130000", 1795525200, ""), ("2026-11-26-130000", 1795698000, ", [3277] = 0")):
        with open(os.path.join(tsm, f"tradebook-{stamp}.lua"), "w", encoding="utf-8") as f:
            f.write(f'''TradebookDB = {{ ["version"] = 5, ["characters"] = {{ ["Tester"] = {{ ["name"] = "Tester", ["lastSeen"] = {saved},
                ["professions"] = {{ [129] = {{ ["name"] = "First Aid", ["rank"] = 90, ["max"] = 150, ["recipes"] = {{ [3275] = 3, [7928] = 1{more} }} }} }},
                ["cooldowns"] = {{ ["r18560"] = {{ ["id"] = 18560, ["at"] = 1795800000 }} }} }} }},
                ["recipes"] = {{ [3275] = {{ ["n"] = "Linen Bandage", ["o"] = 1251 }}, [3277] = {{ ["n"] = "Wool Bandage" }}, [18560] = {{ ["n"] = "Mooncloth" }} }} }}''')
    cache = os.path.join(data, "items.json")
    with open(cache, "w", encoding="utf-8") as f:
        json.dump({"1234": {"name": "Sword", "quality": 3, "icon": "sword", "kind": None, "bind": "equip"},
                   "16900": {"name": "Helm", "quality": 4, "icon": "helm", "kind": None, "bind": "equip"},
                   "2589": {"name": "Linen", "quality": 1, "icon": "cloth", "kind": None, "bind": ""},
                   "9588": {"name": "Ring", "quality": 4, "icon": "ring", "kind": None, "bind": "pickup"}}, f)
    d = coll.build(tsm, os.path.join(data, "collection.json"), cache, os.path.join(data, "approved"), fetch=False)
    assert [(i["id"], i["name"]) for i in d["items"]] == [(1234, "Sword")], d["items"]  # bind on pickup: not listed
    (c,) = d["characters"]
    p, cooking = sorted(c["professions"], key=lambda p: p["name"] != "First Aid")  # Cooking: only the addon has it
    assert (cooking["level"], cooking["max"], [(r["spell"], r["name"]) for r in cooking["recipes"]]) == (10, 75, [(2538, "Charred Wolf Meat")]), cooking
    assert (d["uploads"], p["level"], p["max"]) == (1, 90, 150), (d["uploads"], p)
    assert [(r["spell"], r["name"], r["firstSeen"]) for r in p["recipes"]] == [
        (3275, "Linen Bandage", None), (7928, "Silk Bandage", None), (3277, "Wool Bandage", "2026-11-26")], p["recipes"]
    assert c["cooldowns"] == [{"spell": 18560, "name": "Mooncloth", "ready": 1795800000}], c["cooldowns"]
    a = d["addon"]
    assert a["uploads"] == 1 and a["mountsRead"] and a["petsRead"], a
    assert [(m["spell"], m["name"], m["who"]) for m in a["mounts"]] == [(470, None, ["Tester"]), (458, "Brown Horse", ["Tester"])], a["mounts"]
    assert a["pets"] == [{"species": 40, "npc": 7385, "spell": None, "name": "Cat", "count": 2, "who": ["Tester"]}], a["pets"]
    (c,) = a["characters"]
    assert (c["name"], c["realm"], c["class"], c["wornRead"]) == ("Tester", "Testrealm", "MAGE", True), c
    assert [(w["slot"], w["id"], w["name"], w["quality"]) for w in c["worn"]] == [(1, 16900, "Helm", 4), (16, 1234, "Sword", 3)], c["worn"]
    profs = {p["name"]: p for p in c["professions"]}
    assert profs["First Aid"]["missing"] == [{"spell": 3276, "name": "Heavy Linen Bandage"}], profs
    assert (profs["First Aid"]["known"], profs["First Aid"]["skill"], profs["Cooking"]["missing"]) == (1, 80, None), profs


def wowhead(version=16001, t=None):
    """The shape of a real +Wowhead_Looter.lua: sessions of events, the zones in wlUnit and wlObject."""
    return f'''
wlTime = {NOW}
wlVersion = {version}
wlEvent = {{
["Tester^Other Realm"] = {{
{{ {{ ["date"] = "1^2^2026", ["what"] = "login", }},
  {{ ["action"] = "Killing", ["what"] = "loot", ["id"] = "1502", ["kind"] = "npc", ["dd"] = 0, ["drop"] = {{ "2589^2^0^<nil>", "coin^3^0^<nil>", }}, }},
  {{ ["what"] = "loot", ["dd"] = 0, ["drop"] = {{ "coin^4^0^<nil>", "1366^1^0^<nil>", }}, }},
  {{ ["action"] = "Opening", ["what"] = "loot", ["id"] = "164662", ["kind"] = "object", ["drop"] = {{ "11127^1^0^<nil>", }}, }},
  {{ ["action"] = "Opening", ["what"] = "loot", ["id"] = "35591", ["kind"] = "object", ["drop"] = {{ "6303^1^0^<nil>", }}, }},
  {{ ["action"] = "Skinning", ["what"] = "loot", ["id"] = "1502", ["kind"] = "npc", ["drop"] = {{ "2318^1^0^<nil>", }}, }},
  {{ ["action"] = "Killing", ["what"] = "loot", ["id"] = "1502", ["kind"] = "npc", ["drop"] = {{ "0^0^0^0", }}, }},
  {{ ["what"] = "quest", ["questid"] = 363, ["complete"] = "{"long text " * 60}", }},
}}, }},
}}
wlObject = {{ ["164662"] = {{ ["0^Tirisfal Glades"] = {{ }}, }}, }}
wlUnit = {{ ["Season-0"] = {{ ["1502"] = {{ ["health"] = nil --[[ secret value ]],
  ["name"] = {{ ["Wretched Zombie"] = "enUS", }},
  ["spec"] = {{ [0] = {{ [1] = {{ ["loc"] = {{ ["Tirisfal Glades"] = {{ }}, }}, }}, }}, }}, }}, }}, }}
'''.encode()


def combatlog(rows, build="1.60.1"):
    """What site/upload/combatlog.js sends for a combat log: one death per mob (npc, GUID end, t, name, inst, instId)."""
    ev = "\n".join(f'{{ ["id"] = "log:Creature-0-1-{iid or 0}-1-{npc}-{g}", ["type"] = "death", ["t"] = {t}, ["npc"] = {npc}, '
                   f'["name"] = "{name}"' + (f', ["inst"] = "{inst}", ["instId"] = {iid}' if inst else "") + " },"
                   for npc, g, t, name, inst, iid in rows)
    return f'''LootTrackerForeverDB = {{
["format"] = 1, ["game"] = "forever", ["via"] = "combatlog", ["realm"] = "", ["player"] = "Logger",
["guid"] = "Player-1-Logger", ["addon"] = "combatlog-{build}",
["events"] = {{
{ev}
}},
}}
'''.encode()


def call(method, url, body=None, code=None):
    h = {"X-Upload-Code": code} if code else {}
    if isinstance(body, dict):
        body = json.dumps(body).encode()
    r = urllib.request.Request(f"http://127.0.0.1:{PORT}{url}", data=body, method=method, headers=h)
    try:
        with urllib.request.urlopen(r) as x:
            return x.status, json.load(x)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def empty_realm(data):
    """Since 2026-11-22 the game gives an empty realm: it comes from the realm number in the character ID."""
    sys.path.insert(0, HERE)
    from convert_wowhead import convert, realm_of
    from luadata import Parser
    assert realm_of("", "Player-6949-00A39D60") == "CAMWOW EU5 Realm 7 PvE" and realm_of("", "Player-12-AB") == "Realm 12"
    assert realm_of("Own", "Player-6949-1") == "Own" and realm_of("", None) == ""
    wl = wowhead().decode().replace("Tester^Other Realm", "Tester^")
    db = convert(Parser(wl + '\nwlProfileData = { ["Tester^"] = { ["guid"] = "Player-6949-00F53B05", }, }\n').parse_file())
    assert db["realm"] == "CAMWOW EU5 Realm 7 PvE" and db["events"][0]["char"] == "Tester-CAMWOW EU5 Realm 7 PvE", db
    # an addon file: the file's own character and one in chars, both without a realm
    raw = save("Blank").replace(b'["realm"] = "Testrealm"', b'["realm"] = ""').replace(
        b'["format"] = 1,', b'["format"] = 1, ["chars"] = { ["Player-1-Alt"] = { player = "Alt", realm = "" } },').replace(
        b'id = "Player-1-Blank:2"', b'id = "Player-1-Alt:2"')
    path = os.path.join(data, "blank.lua")
    with open(path, "wb") as f:
        f.write(raw)
    r = json.loads(subprocess.run([sys.executable, os.path.join(HERE, "validate.py"), path], capture_output=True, check=True).stdout)
    assert r["ok"] and r["summary"]["characters"] == ["Alt-Realm 1", "Blank-Realm 1"], r
    os.remove(path)


def main():
    data = tempfile.mkdtemp(prefix="forever-test-")
    empty_realm(data)
    env = dict(os.environ, LOOT_UPLOAD_DATA=data, LOOT_UPLOAD_PORT=str(PORT), LOOT_UPLOAD_PER_HOUR="100",
               FOREVER_OLD_UPLOADS="1")  # Wowhead Looter files: still tested, though the site refuses them
    # As on the site: a Wowhead Looter file is refused with a message, our own addon's file isn't
    plain = {k: v for k, v in os.environ.items() if k != "FOREVER_OLD_UPLOADS"}
    for name, body, says in (("wowhead", wowhead(), "no longer needed"), ("own", save(), None)):
        path = os.path.join(data, name + ".lua")
        with open(path, "wb") as f:
            f.write(body)
        r = json.loads(subprocess.run([sys.executable, "-I", os.path.join(HERE, "validate.py"), path, path + ".converted"],
                                      capture_output=True, check=True, env=plain).stdout)
        assert r["ok"] == (says is None) and (says or "") in r.get("error", ""), (name, r)
        assert not os.path.exists(path + ".converted")
        os.remove(path)
    srv = subprocess.Popen([sys.executable, os.path.join(HERE, "server.py")], env=env, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                call("GET", "/admin/api/list")
                break
            except OSError:
                time.sleep(.1)
        assert call("POST", "/upload/api/upload", save(), "wrong")[0] == 403
        s, r = call("POST", "/admin/api/code", {"name": "Tester"})
        assert s == 200, r
        code = r["code"]

        refused = {
            "V+ file": b'LootTrackerDB = { version = 4, events = {} }',
            "code": b'LootTrackerForeverDB = { format = 1, game = "forever", x = os.execute("id") }',
            "function": b'LootTrackerForeverDB = function() end',
            "other game": save().replace(b'"forever"', b'"classic"'),
            "not a character": save().replace(b'id = "Player-1-Tester:', b'id = "Mallory:'),
            "bad killer": save().replace(b'by = "party"', b'by = "boss"'),
            "hidden kill with a mob": save().replace(b'hidden = 1, grp', b'hidden = 1, npc = 5, grp'),
            "forged wowhead": save().replace(b'["format"] = 1', b'["via"] = "wowhead", ["format"] = 1'),
            "other game wowhead": wowhead(version=11508),
            "wowhead with code": wowhead() + b'wlEvil = os.execute("id")',
            "not wowhead keys": wowhead() + b'Other = 1',
            "future": save().replace(str(NOW + 1).encode(), str(NOW + 900000).encode()),
            "bad item": save().replace(b"id = 2589", b"id = -1"),
            "unknown key": save(extra='["evil"] = 1,'),
            "bad craft": save().replace(b'type = "got", item = 1234, count = 1, who = "Bob"', b'type = "made", item = 1234, count = 0'),
            "bad skill": save().replace(b'src = "object", obj = 1731', b'src = "object", obj = 1731, how = "gather", skill = -2'),
            "bad worn slot": save(extra=COLLECTION.replace("slot = 16", "slot = 30")),
            "collection not a character": save(extra=COLLECTION.replace('["Player-1-Tester"] = {', '["Mallory"] = {')),
            "unknown collection part": save(extra=COLLECTION.replace("t = ", "evil = 1, t = ")),
            "bad recipe": save(extra=COLLECTION.replace("known = { 3275 }", 'known = { "x" }')),
            "bad transmog count": save(extra=COLLECTION.replace("have = 12", "have = -1")),
            "bad look ID": save(extra=LOOKS.replace("a 1 z", "a 0 z")),
            "look ID that isn't one": save(extra=LOOKS.replace("a 1 z", "a -1 z")),
            "wrong number of looks": save(extra=LOOKS.replace("n = 3", "n = 4")),
            "bad look in the game's list": save(extra=LOOKS.replace("5 1", "zzzzzz")),
            "bad look category": save(extra=LOOKS.replace("cat = 1", "cat = 99")),
            "unknown looks part": save(extra=LOOKS.replace("n = 3", "n = 3, evil = 1")),
            "combat log from Classic Era": combatlog([(448, "0A", NOW, "Hogger", None, None)], build="1.15.7"),
            "combat log death with the wrong NPC": combatlog([(448, "0A", NOW, "Hogger", None, None)]).replace(b'["npc"] = 448', b'["npc"] = 449'),
            "combat log with loot": combatlog([(448, "0A", NOW, "Hogger", None, None)]).replace(b'"death"', b'"loot"'),
            "combat log with more data": combatlog([(448, "0A", NOW, "Hogger", None, None)]).replace(b'["name"] = "Hogger"', b'["name"] = "Hogger", ["who"] = "Bob"'),
            "death in a save file": save().replace(b'type = "boss", encounter = 7, name = "VanCleef", inst = "Deadmines", size = 5, ok = 1', b'type = "death", npc = 7'),
        }
        for name, body in refused.items():
            s, r = call("POST", "/upload/api/upload", body, code)
            assert s == 422, (name, s, r)
            print(f"refused {name}: {r['error']}")

        s, r = call("POST", "/upload/api/upload", save(), code)
        assert s == 200 and r["summary"]["corpses"] == 2 and r["summary"]["bosses"] == 2 and r["summary"]["kills"] == 7, r
        uid = call("GET", "/admin/api/list")[1]["queue"][0]["id"]
        s, p = call("GET", f"/admin/api/preview?id={uid}")
        assert s == 200 and p["new"] == 13 and p["kills"] == 7 and p["mobs"][0]["name"] == "Hogger", p
        s, r = call("POST", "/admin/api/approve", {"id": uid})
        assert s == 200, r
        assert os.path.exists(os.path.join(data, "rebuild-requested"))

        # The same events again (not cleared) plus one new corpse: the new upload's old events count once.
        # This one has the addon's collection snapshot (0.6.0).
        s, r = call("POST", "/upload/api/upload", save(start=1, extra=COLLECTION + LOOKS), code)
        assert s == 200 and r["summary"]["collection"] == 1 and r["summary"]["looks"] == 3, r
        uid2 = call("GET", "/admin/api/list")[1]["queue"][0]["id"]
        assert call("GET", f"/admin/api/preview?id={uid2}")[1]["known"] == 13
        assert call("POST", "/admin/api/approve", {"id": uid2})[0] == 200
        s, r = call("POST", "/admin/api/code", {"name": "Second"})
        assert call("POST", "/upload/api/upload", save("Second"), r["code"])[0] == 200
        uid3 = call("GET", "/admin/api/list")[1]["queue"][0]["id"]
        assert call("POST", "/admin/api/approve", {"id": uid3})[0] == 200

        # A Wowhead Looter file: converted, reviewed like any upload, sent twice counts once, and the original is kept
        for _ in range(2):
            s, r = call("POST", "/upload/api/upload", wowhead(), code)
            assert s == 200 and r["summary"]["via"] == "wowhead" and r["summary"]["corpses"] == 1, r
            assert r["summary"]["characters"] == ["Tester-Other Realm"], r
            uid = call("GET", "/admin/api/list")[1]["queue"][0]["id"]
            p = call("GET", f"/admin/api/preview?id={uid}")[1]
            assert p["events"] == 3 and p["mobs"][0]["id"] == 1502 and p["mobs"][0]["name"] == "Wretched Zombie", p
            assert call("POST", "/admin/api/approve", {"id": uid})[0] == 200
        assert os.path.exists(os.path.join(data, "wowhead-raw", "Tester", uid + ".lua.gz"))

        # Two characters in one file (it's shared by the account): each gets its own events, with or without a name
        s, r = call("POST", "/admin/api/code", {"name": "Account"})
        code2 = r["code"]
        two = save("Fourth").replace(b'["format"] = 1,', b'["format"] = 1, ["chars"] = { ["Player-1-Alt"] = { player = "Alt", realm = "Testrealm" } },')
        two = two.replace(b'id = "Player-1-Fourth:2"', b'id = "Player-1-Alt:2"').replace(b'id = "Player-1-Fourth:3"', b'id = "Player-1-Nameless:3"')
        s, r = call("POST", "/upload/api/upload", two, code2)
        assert s == 200 and r["summary"]["characters"] == ["Alt-Testrealm", "Fourth-Testrealm", "Player-1-Nameless"], r
        uid5 = call("GET", "/admin/api/list")[1]["queue"][0]["id"]
        assert call("POST", "/admin/api/approve", {"id": uid5})[0] == 200

        collection_page(data)
        out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(data, "loot.json")
        subprocess.run([sys.executable, os.path.join(HERE, "build_site.py"), data, out], check=True)
        with open(out, encoding="utf-8") as f:
            d = json.load(f)
        # 2 corpses each, not 6; plus one empty kill of each player's; plus Wowhead's corpse, once
        assert d["totals"]["corpses"] == 7 and d["uploaders"] == 6 and d["totals"]["kills"] == 10, d["totals"]
        assert {"Alt-Testrealm", "Player-1-Nameless", "Fourth-Testrealm"} <= {p["name"] for p in d["players"]}
        # hidden dungeon kills count for the player only, never for a mob; and since 0.7.1 a corpse the player looted
        # with no kill record (A2: 7 kill events + 1) is a kill of theirs too
        assert next(p for p in d["players"] if p["name"] == "Tester-Testrealm")["kills"] == 8
        hog = d["mobs"][0]
        assert (hog["id"], hog["kills"], hog["corpses"], hog["empty"], hog["copper"]) == (448, 9, 6, 3, 600), hog
        zombie = next(m for m in d["mobs"] if m["id"] == 1502)
        assert (zombie["kills"], zombie["name"], zombie["copper"]) == (1, "Wretched Zombie", 3), zombie
        assert next(z for z in d["zones"] if z["name"] == "Tirisfal Glades")["corpses"] == 1
        assert d["totals"]["gathered"] == 1, d["totals"]  # the fishing bobber isn't chest loot

        # The same corpse looted by two players (or twice after a reload): one kill, both shares of the loot
        s, r = call("POST", "/admin/api/code", {"name": "Third"})
        shared = save("Third").replace(b'g = "A1Third"', b'g = "A1Tester"')
        assert call("POST", "/upload/api/upload", shared, r["code"])[0] == 200
        uid4 = call("GET", "/admin/api/list")[1]["queue"][0]["id"]
        assert call("POST", "/admin/api/approve", {"id": uid4})[0] == 200
        subprocess.run([sys.executable, os.path.join(HERE, "build_site.py"), data, out], check=True)
        with open(out, encoding="utf-8") as f:
            hog = json.load(f)["mobs"][0]
        assert (hog["corpses"], hog["kills"]) == (7, 11), hog
        # every one of the 7 corpses had cloth; the one looted twice counts once as a drop, with both amounts
        assert [(x["times"], x["count"]) for x in hog["drops"] if x["id"] == 2589] == [(7, 12)], hog
        assert d["bosses"][0]["kills"] == 3 and d["bosses"][0]["wipes"] == 3 and d["bosses"][0]["bestSecs"] == 95
        assert all(not z["instance"] for z in d["zones"]), d["zones"]
        fish = next(g for g in d["gathering"] if g["skill"] == "Fishing")
        assert fish["source"] == {"kind": "zone", "name": "Unknown"} or fish["source"]["kind"] == "zone", fish

        # 0.5.0: instances with runs, gathering by skill and source, crafting, class per character
        s, r = call("POST", "/admin/api/code", {"name": "Crafter"})
        crafter = save("Crafter", extra='["chars"] = { ["Player-1-Crafter"] = { player = "Crafter", realm = "Testrealm", class = "PRIEST", faction = "Horde" } },')
        rfc = 'zone = "Orgrimmar", inst = "Ragefire Chasm", instId = 389, diff = "Normal"'
        more = " ".join([
            f'{{ id = "Player-1-Crafter:50", t = {NOW + 50}, type = "loot", src = "mob", npc = 11520, g = "R1", {rfc}, copper = 30, items = {{ {{ id = 14148, count = 1, q = 3 }}, {{ id = 2589, count = 1, q = 1 }} }} }},',
            f'{{ id = "Player-1-Crafter:51", t = {NOW + 60}, type = "boss", encounter = 2733, name = "Taragaman", ok = 1, secs = 21, {rfc} }},',
            # a reset and a quick run: the same boss dead again 10 minutes later is a new run
            f'{{ id = "Player-1-Crafter:60", t = {NOW + 660}, type = "boss", encounter = 2733, name = "Taragaman", ok = 1, secs = 19, {rfc} }},',
            # who got what, from the loot chat: someone else's drop and the uploader's own
            f'{{ id = "Player-1-Crafter:65", t = {NOW + 55}, type = "got", item = 14149, count = 1, who = "Osqq Forever", {rfc} }},',
            f'{{ id = "Player-1-Crafter:66", t = {NOW + 56}, type = "got", item = 14148, count = 1, who = "Crafter", {rfc} }},',
            # the drop disenchanted during the run: the run says so, so its value isn't counted twice
            f'{{ id = "Player-1-Crafter:67", t = {NOW + 58}, type = "loot", src = "other", how = "gather", skill = 13262, ["from"] = 14148, {rfc}, items = {{ {{ id = 14343, count = 2, q = 3 }} }} }},',
            f'{{ id = "Player-1-Crafter:52", t = {NOW + 50 + 7200}, type = "loot", src = "mob", npc = 11520, g = "R2", {rfc}, items = {{ {{ id = 14148, count = 1, q = 3 }} }} }},',
            f'{{ id = "Player-1-Crafter:53", t = {NOW + 70}, zone = "Durotar", type = "loot", src = "object", obj = 1617, how = "gather", skill = 2366, items = {{ {{ id = 765, count = 2, q = 1 }} }} }},',
            f'{{ id = "Player-1-Crafter:54", t = {NOW + 71}, zone = "Durotar", type = "loot", src = "other", how = "gather", skill = 13262, ["from"] = 2582, items = {{ {{ id = 10940, count = 1, q = 1 }} }} }},',
            f'{{ id = "Player-1-Crafter:55", t = {NOW + 72}, zone = "Durotar", type = "loot", src = "other", how = "gather", items = {{ {{ id = 10938, count = 1, q = 2 }} }} }},',
            f'{{ id = "Player-1-Crafter:56", t = {NOW + 73}, zone = "Durotar", type = "made", item = 1251, count = 2, spell = 3275 }},',
            f'{{ id = "Player-1-Crafter:57", t = {NOW + 74}, zone = "Durotar", type = "made", item = 1251, count = 1 }},',
            # 0.5.0 tagged a corpse opened just after a disenchant as part of it, twice: one normal corpse
            f'{{ id = "Player-1-Crafter:58", t = {NOW + 75}, zone = "Durotar", type = "loot", src = "mob", npc = 3098, g = "D1", how = "gather", skill = 13262, items = {{ {{ id = 6379, count = 1, q = 2 }} }} }},',
            f'{{ id = "Player-1-Crafter:59", t = {NOW + 75}, zone = "Durotar", type = "loot", src = "mob", npc = 3098, g = "D1", how = "gather", skill = 13262, items = {{ {{ id = 6379, count = 1, q = 2 }} }} }},',
            # a group kill nobody looted: a kill on the Mobs tab, not in the rates
            f'{{ id = "Player-1-Crafter:64", t = {NOW + 83}, zone = "Durotar", type = "kill", npc = 4196, name = "Silithid Swarm", g = "S1", by = "party", grp = 2, tap = 1, xp = 1 }},',
            # a battleground: player kills, a little copper, a Mark of Honor saved as crafting; none of it on the site
            f'{{ id = "Player-1-Crafter:61", t = {NOW + 80}, zone = "Warsong Gulch", inst = "Warsong Gulch", instId = 489, diff = "", type = "kill", hidden = 1, grp = 9 }},',
            f'{{ id = "Player-1-Crafter:62", t = {NOW + 81}, zone = "Warsong Gulch", inst = "Warsong Gulch", instId = 489, diff = "", type = "loot", src = "other", g = "BG1", copper = 37, items = {{ }} }},',
            f'{{ id = "Player-1-Crafter:69", t = {NOW + 81}, zone = "Darkspear Islands", inst = "Darkspear Islands", instId = 2997, diff = "", type = "loot", src = "other", g = "BG9", copper = 37, items = {{ }} }},',
            f'{{ id = "Player-1-Crafter:70", t = {NOW + 10}, zone = "Darkspear Islands", inst = "Darkspear Islands", instId = 2997, diff = "", type = "got", item = 14148, count = 1, who = "Someone" }},',
            f'{{ id = "Player-1-Crafter:71", t = {NOW + 10}, zone = "Warsong Gulch", inst = "Warsong Gulch", instId = 489, diff = "", type = "got", item = 14148, count = 1, who = "Someone Else" }},',
            f'{{ id = "Player-1-Crafter:63", t = {NOW + 82}, zone = "Warsong Gulch", inst = "Warsong Gulch", instId = 489, diff = "", type = "made", item = 20558, count = 3, spell = 984 }},',
        ])
        crafter = crafter.replace(b'["events"] = { ', b'["events"] = { ' + more.encode() + b' ')
        s, r = call("POST", "/upload/api/upload", crafter, r["code"])
        assert s == 200, r
        uid6 = call("GET", "/admin/api/list")[1]["queue"][0]["id"]
        assert call("POST", "/admin/api/approve", {"id": uid6})[0] == 200
        # A combat log (TODO 8), sent twice: dungeon deaths the addon couldn't name become kills, once each
        log = combatlog([
            (11520, "00A1", NOW + 45, "Ragefire Trogg", "Ragefire", 389),  # the corpse looted at NOW + 50: same mob
            (11520, "00A2", NOW + 46, "Ragefire Trogg", "Ragefire", 389),  # nobody looted this one: a kill more
            (11518, "00A3", NOW + 47, "Jergosh", "Ragefire", 389),         # a mob the addon never saw there
            (4196, "00A4", NOW + 85, "Silithid Swarm", None, None),        # the addon's kill at NOW + 83: same mob
            (3000, "00A5", NOW + 90, "Sentinel", "Warsong Gulch", 489),    # a battleground: left out
        ])
        for _ in range(2):
            s, r = call("POST", "/upload/api/upload", log, code)
            assert s == 200 and r["summary"]["kills"] == 5 and r["summary"]["via"] == "combatlog", r
            assert r["summary"]["characters"] == ["Logger-Realm 1"], r
            uid7 = call("GET", "/admin/api/list")[1]["queue"][0]["id"]
            assert call("POST", "/admin/api/approve", {"id": uid7})[0] == 200
        subprocess.run([sys.executable, os.path.join(HERE, "build_site.py"), data, out], check=True)
        with open(out, encoding="utf-8") as f:
            d = json.load(f)
        rf = next(i for i in d["instances"] if i["name"] == "Ragefire Chasm")
        assert (rf["runs"], rf["corpses"], rf["items"], rf["copper"], rf["bossKills"]) == (3, 2, 3, 30, 2), rf
        # the mob's name comes from the combat log (the addon had none for it)
        assert rf["drops"] == [{"id": 14148, "q": 3, "times": 2, "count": 2, "npc": 11520, "npcName": "Ragefire Trogg"},
                               {"id": 2589, "q": 1, "times": 1, "count": 1, "npc": 11520, "npcName": "Ragefire Trogg"}], rf["drops"]
        # each run on its own, newest first: the first one (the other test characters were in it too) has the log's
        # two extra deaths
        runs = rf["runList"]
        assert [(r["corpses"], r["kills"], r["bosses"]) for r in runs] == [
            (1, 1, []), (0, 0, ["Taragaman"]), (1, 3, ["Taragaman"])], runs
        assert [r["start"] - NOW for r in runs[:2]] == [7250, 660], runs
        assert "Crafter-Testrealm" in runs[2]["chars"] and runs[2]["copper"] == 30 and runs[2]["secs"] > 0, runs[2]
        assert [i["id"] for i in runs[2]["items"]] == [14148, 2589], runs[2]["items"]
        assert [(m["id"], m["kills"], m["name"]) for m in runs[2]["mobs"]] == [(11520, 2, "Ragefire Trogg"), (11518, 1, "Jergosh")], runs[2]["mobs"]
        assert [(g["id"], g["who"], g["q"]) for g in runs[2]["got"]] == [(14149, "Osqq Forever", None), (14148, "Crafter", 3)], runs[2]["got"]
        assert [r["de"] for r in runs] == [[], [], [{"id": 14148, "got": [{"id": 14343, "count": 2}]}]], runs
        # the Overview's drop feed: the uploader's own line gets its mob from the loot window; an item of unknown
        # quality (no quality.json here) stays out
        feed = [(g["id"], g["who"], g.get("npcName"), g["place"]) for g in d["recent"] if g["place"] == "Ragefire Chasm"]
        assert feed == [(14148, "Crafter", "Ragefire Trogg", "Ragefire Chasm")], d["recent"]
        # "disenchanted into": the uploader's own line linked to their later disenchant of that item; others' lines never
        into = [{"id": 14343, "count": 2}]
        assert [g.get("deInto") for g in runs[2]["got"]] == [None, into], runs[2]["got"]
        assert next(g for g in d["recent"] if g["id"] == 14148).get("deInto") == into, d["recent"]
        assert (rf["avgSecs"], rf["last"], rf["chests"]) == (runs[2]["secs"], NOW + 7250, 0), rf
        assert [(m["id"], m["kills"], m["corpses"]) for m in rf["mobs"]] == [(11520, 3, 2), (11518, 1, 0)], rf["mobs"]
        assert rf["kills"] == 4 and rf["bosses"][0]["name"] == "Taragaman", rf
        assert "Ragefire" not in {i["name"] for i in d["instances"]}  # the log's name gives way to the addon's
        assert d["totals"]["logDeaths"] == 4, d["totals"]
        trogg = next(m for m in d["mobs"] if m["id"] == 11520)
        assert (trogg["seen"], trogg["kills"]) == (3, 2), trogg
        assert next(m for m in d["mobs"] if m["id"] == 11518)["name"] == "Jergosh"
        assert "Logger-Realm 1" not in {p["name"] for p in d["players"]}  # deaths aren't a player's kills
        dm = next(i for i in d["instances"] if i["name"] == "Deadmines")
        assert dm["bossKills"] == 5 and dm["corpses"] == 0, dm
        # loot in Darkspear Islands counts like an open-world place's; in the other battlegrounds it's left out
        assert [(g["id"], g["who"], g["inst"]) for g in d["recent"] if g["place"] in ("Darkspear Islands", "Warsong Gulch")] == [(14148, "Someone", False)], d["recent"]
        assert not {"Warsong Gulch", "Darkspear Islands"} & ({i["name"] for i in d["instances"]} | {z["name"] for z in d["zones"]}), d["instances"]
        g = {(x["skill"], json.dumps(x["source"], sort_keys=True)): x for x in d["gathering"]}
        herb = g[("Herbalism", '{"id": 1617, "kind": "object"}')]
        assert herb["times"] == 1 and herb["items"] == [{"id": 765, "q": 1, "times": 1, "count": 2}], herb
        de = g[("Disenchanting", '{"kind": "items"}')]  # one row; the items that went in are its list
        assert de["times"] == 3 and {i["id"] for i in de["items"]} == {10940, 10938, 14343}, de
        assert sorted((f for f in de["from"] if f["id"] != 14148), key=lambda f: -f["id"]) == [{"id": 2582, "times": 1, "got": [{"id": 10940, "q": 1, "count": 1}]},
                              {"id": 0, "times": 1, "got": [{"id": 10938, "q": 2, "count": 1}]}], de["from"]
        assert d["crafting"] == [{"id": 1251, "times": 2, "count": 3, "spell": 3275, "by": ["Crafter-Testrealm"]}], d["crafting"]
        c = next(p for p in d["players"] if p["name"] == "Crafter-Testrealm")
        assert (c["class"], c["faction"], c["gathers"], c["crafts"]) == ("PRIEST", "Horde", 4, 2), c
        assert c["made"] == [{"id": 1251, "count": 3, "q": None}] and {i["id"] for i in c["gathered"]} == {765, 10940, 10938, 14343}, c
        assert 14148 in {i["id"] for i in c["loot"]} and 765 not in {i["id"] for i in c["loot"]}, c["loot"]
        assert d["totals"]["crafted"] == 3, d["totals"]
        boar = next(m for m in d["mobs"] if m["id"] == 3098)
        assert (boar["corpses"], boar["drops"][0]["id"], boar["drops"][0]["times"]) == (1, 6379, 1), boar
        swarm = next(m for m in d["mobs"] if m["id"] == 4196)
        assert (swarm["seen"], swarm["kills"], swarm["name"]) == (1, 0, "Silithid Swarm"), swarm
        hog = next(m for m in d["mobs"] if m["id"] == 448)
        assert hog["seen"] > hog["kills"] and d["totals"]["seen"] == sum(m["seen"] for m in d["mobs"]), (hog, d["totals"])
        print("ok: refusals, review, approve, duplicate events, site build, instances, gathering, crafting, 0.5.0 repair, quick runs, empty realm, battlegrounds, kills seen, collection snapshot, combat logs, runs, who got what, drop feed, disenchanted into")
    finally:
        srv.terminate()
        srv.wait()
        shutil.rmtree(data, ignore_errors=True)


if __name__ == "__main__":
    main()
