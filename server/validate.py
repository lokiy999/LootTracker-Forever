#!/usr/bin/env python3
"""Check an uploaded LootTrackerForever.lua or +Wowhead_Looter.lua and print a JSON summary (or why it's refused).

    python3 -I validate.py <file> [converted out]
        -> stdout: {"ok": true, "summary": {...}} or {"ok": false, "error": "..."}

server.py runs this in its own process with a time and memory limit. The file is read as Lua *data* (luadata.py, never
run) and must be exactly the table in docs/FORMAT.md: game "forever", format 1. A V+ LootTracker.lua is refused.
A Wowhead Looter file is refused since 2027-01-02 (TAKE_WOWHEAD); before, it was converted first (convert_wowhead.py) and the result, written to [converted out], gets the same
checks; {"converted": true} then says to keep that file instead of the upload.
"""
import json
import math
import os
import re
import resource
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from convert_wowhead import NotForever, convert, is_wowhead, realm_of, to_lua  # noqa: E402
from looks import unpack  # noqa: E402
from luadata import Parser, as_list  # noqa: E402

# The site no longer takes Wowhead Looter files (Lokiy, 2027-01-02): LootTracker Forever has all they held. Those approved
# before stay in use. FOREVER_OLD_UPLOADS=1 takes them again (the tests do)
TAKE_WOWHEAD = os.environ.get("FOREVER_OLD_UPLOADS") == "1"
MEMORY_LIMIT = 1024 * 1024 * 1024  # bytes of address space for this process
CPU_LIMIT = 60                      # seconds
MAX_DEPTH = 10
MAX_NODES = 5_000_000               # values in the whole file
MAX_STRING = 200
MIN_TIME = 1767225600               # 2026-01-01: earlier timestamps are wrong
FUTURE_SLACK = 2 * 86400

TOP_KEYS = {"format", "game", "realm", "player", "guid", "chars", "faction", "class", "addon", "interface", "seq", "session",
            "settings", "events", "stats", "skipped", "errors", "lastError", "via", "converted", "collection", "looks"}
EVENT_TYPES = {"loot", "kill", "boss", "got", "won", "made", "login"}
SOURCES = {"mob", "object", "other"}
KILLERS = {"me", "party", "pet"}
EVENT_ID = re.compile(r"^(Player-\d+-\w+):\d+$")  # the file is shared by an account: each event names its character
# A combat log upload (site/upload/combatlog.js): one "death" per mob, its id the mob's real GUID from the log, so the
# same death in two players' logs is one event. The game version must be Forever's (1.60 and up; Classic Era is 1.15).
LOG_ID = re.compile(r"^log:Creature-\d+-\d+-\d+-\d+-(\d+)-[0-9A-Fa-f]+$")
LOG_ADDON = re.compile(r"^combatlog-1\.(6\d|[7-9]\d)\.\d+$")
CHAR_ID = re.compile(r"^Player-\d+-\w+$")
SNAPSHOT_KEYS = {"t", "mounts", "pets", "worn", "recipes", "transmog"}
SNAPSHOT_ROWS = {  # part -> the fields one row may have (FORMAT.md, "Collection snapshot")
    "mounts": {"id", "spell", "npc", "name"},
    "pets": {"species", "npc", "spell", "name", "n"},
    "worn": {"slot", "id", "q"},
    "transmog": {"cat", "name", "have", "total"},  # 0.6.1
}
COUNTS = {"q", "have", "total"}  # fields that may be 0; every other number in a row is an ID
LOOK_KEYS = {"t", "n", "owned", "build", "list"}
MAX_LOOKS = 100_000                 # more than the game has
PROFESSION_KEYS = {"skill", "max", "t", "known", "unknown"}


class Refused(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Refused(msg)


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def walk(v, depth=0, count=None):
    """Every value: depth, total count, string length, finite numbers."""
    count = count if count is not None else [0]
    count[0] += 1
    need(count[0] <= MAX_NODES, "The file has far more data than a LootTracker Forever save can have.")
    need(depth <= MAX_DEPTH, "The file is nested deeper than a LootTracker Forever save.")
    if isinstance(v, str):
        need(len(v) <= MAX_STRING, "The file has a text value that is far too long.")
    elif isinstance(v, float):
        need(math.isfinite(v) and abs(v) <= 1e13, "The file has an impossible number.")
    elif is_int(v):
        need(abs(v) <= 10 ** 13, "The file has an impossible number.")
    elif isinstance(v, dict):
        for k, x in v.items():
            walk(k, depth + 1, count)
            walk(x, depth + 1, count)
    elif isinstance(v, list):
        for x in v:
            walk(x, depth + 1, count)
    return count[0]


def character(db, guid):
    """"Name-Realm" of a character in the file. One the file has no name for keeps its ID: see docs/FORMAT.md."""
    if guid == db.get("guid"):
        return f"{db['player']}-{realm_of(db['realm'], guid)}"
    c = db.get("chars")
    c = c.get(guid) if isinstance(c, dict) else None
    if isinstance(c, dict) and isinstance(c.get("player"), str) and isinstance(c.get("realm"), str):
        return f"{c['player']}-{realm_of(c['realm'], guid)}"
    return guid


def opt_id(v):
    return v is None or (is_int(v) and v > 0)


def collection(col):
    """0.6.0: per character, its learned mounts and pets, worn items and recipes. -> how many characters it has."""
    need(isinstance(col, dict) or col == [], "The collection data has the wrong shape.")
    for guid, snap in (col.items() if isinstance(col, dict) else []):
        need(isinstance(guid, str) and CHAR_ID.match(guid), "The collection data doesn't belong to a character.")
        need(isinstance(snap, dict) and set(snap) <= SNAPSHOT_KEYS, "A character's collection data has the wrong shape.")
        need(opt_id(snap.get("t")), "A character's collection data has an invalid time.")
        for part, fields in SNAPSHOT_ROWS.items():
            for row in as_list(snap.get(part)):
                need(isinstance(row, dict) and set(row) <= fields, f"A collection {part} entry has the wrong shape.")
                need(row.get("name") is None or isinstance(row["name"], str), f"A collection {part} entry has an invalid name.")
                need(all(opt_id(v) for k, v in row.items() if k != "name" and k not in COUNTS), f"A collection {part} entry has an invalid ID.")
        for row in as_list(snap.get("transmog")):
            need(is_int(row.get("cat")) and all(row.get(k) is None or (is_int(row[k]) and 0 <= row[k] < 10 ** 6) for k in ("have", "total")),
                 "A transmog category has an invalid count.")
        for row in as_list(snap.get("worn")):
            need(is_int(row.get("slot")) and row["slot"] <= 19 and is_int(row.get("id")), "A worn item has no valid slot or item ID.")
            need(row.get("q") is None or (is_int(row["q"]) and 0 <= row["q"] <= 8), "A worn item has an invalid quality.")
        recipes = snap.get("recipes")
        need(recipes is None or isinstance(recipes, (dict, list)), "A character's recipes have the wrong shape.")
        for prof, p in (recipes.items() if isinstance(recipes, dict) else []):
            need(isinstance(prof, str) and isinstance(p, dict) and set(p) <= PROFESSION_KEYS, "A profession's recipes have the wrong shape.")
            need(all(opt_id(p.get(k)) for k in ("skill", "max", "t")), "A profession has an invalid skill level.")
            need(all(is_int(r) and r > 0 for r in as_list(p.get("known"))), "A known recipe has an invalid ID.")
            for r in as_list(p.get("unknown")):
                need(isinstance(r, dict) and set(r) <= {"id", "name"} and is_int(r.get("id")) and r["id"] > 0
                     and (r.get("name") is None or isinstance(r["name"], str)), "An unknown recipe has the wrong shape.")
    return len(col)


def looks(v):
    """0.8.0: the account's collected looks and the game's list of them (looks.py). -> how many are collected."""
    need(isinstance(v, dict) and set(v) <= LOOK_KEYS, "The transmog looks have the wrong shape.")
    need(opt_id(v.get("t")) and (v.get("build") is None or (isinstance(v["build"], str) and v["build"].isalnum())),
         "The transmog looks have an invalid time or game version.")
    rows = as_list(v.get("list"))
    need(len(rows) <= 40 and all(isinstance(r, dict) and set(r) == {"cat", "ids"} and is_int(r["cat"]) and 1 <= r["cat"] <= 40 for r in rows),
         "The list of transmog looks has the wrong shape.")
    try:
        owned = unpack(as_list(v.get("owned")), MAX_LOOKS)
        for r in rows:
            unpack(as_list(r["ids"]), MAX_LOOKS)
    except ValueError:
        raise Refused("A transmog look has an invalid ID.")
    need(v.get("n") == len(owned), "The number of transmog looks doesn't match their list.")
    return len(owned)


def wowhead(top):
    """A Wowhead Looter file -> our table, or a refusal. Its own keys all start with wl."""
    need(all(k.startswith("wl") for k in top), "This isn't a Wowhead Looter save file.")
    try:
        return convert(top)
    except NotForever as e:
        raise Refused(str(e))
    except (AttributeError, KeyError, TypeError, ValueError, IndexError):
        raise Refused("This Wowhead Looter file can't be read.")


def summarize(text, converted_out=None):
    try:
        top = Parser(text).parse_file()
    except RecursionError:
        raise Refused("The file is nested deeper than a LootTracker Forever save.")
    except (ValueError, IndexError, KeyError, TypeError) as e:
        raise Refused(f"This isn't a LootTracker Forever save file (it can't be read: {str(e)[:80]}).")
    need("LootTrackerDB" not in top, "This is the Vanilla+ LootTracker's file. Upload that one on lokiy.dev/loot/upload.")
    via_wowhead = is_wowhead(top)
    if via_wowhead:
        need(TAKE_WOWHEAD, "Wowhead Looter files are no longer needed. Upload LootTrackerForever.lua instead.")
        db = wowhead(top)
    else:
        need(list(top) == ["LootTrackerForeverDB"], "This isn't a LootTracker Forever save file (it must hold only LootTrackerForeverDB).")
        db = top["LootTrackerForeverDB"]
    need(isinstance(db, dict), "LootTrackerForeverDB is empty or not a table.")
    nodes = walk(db)
    unknown = sorted(set(db) - TOP_KEYS)
    need(not unknown, f"Unknown data in the file: {', '.join(unknown[:5])}.")
    need(db.get("game") == "forever", "This file isn't from WoW Forever.")
    need(db.get("format") == 1, "The addon version in this file isn't supported (update LootTracker Forever).")
    if isinstance(db.get("realm"), str):
        db["realm"] = realm_of(db["realm"], db.get("guid"))  # empty since 2026-11-22: from the character ID
    for k in ("realm", "player"):
        need(isinstance(db.get(k), str) and db[k], f"The file has no {k}.")

    via_log = not via_wowhead and db.get("via") == "combatlog"
    if not via_wowhead:
        need(db.get("via") in (None, "combatlog"), "This isn't a LootTracker Forever save file.")
        need(isinstance(db.get("guid"), str) and CHAR_ID.match(db["guid"]), "The file has no character ID.")
    if via_log:
        need(isinstance(db.get("addon"), str) and LOG_ADDON.match(db["addon"]), "This combat log isn't from WoW Forever.")
        need(not set(db) - {"format", "game", "via", "realm", "player", "guid", "addon", "events"},
             "A combat log upload has data it shouldn't.")
    kinds, ids, times, chars = {}, set(), [], set()
    corpses = items = bosses = kills = 0
    for e in as_list(db.get("events")):
        need(isinstance(e, dict), "An event has the wrong shape.")
        kind = e.get("type")
        need(kind in EVENT_TYPES or (via_log and kind == "death"), "An event has an unknown type.")
        eid = e.get("id")
        need(isinstance(eid, str), "An event has no id.")
        if via_log:
            m = LOG_ID.match(eid)
            need(kind == "death" and m, "A combat log upload may only hold mob deaths.")
            need(e.get("npc") == int(m.group(1)), "A mob death has the wrong NPC ID.")
            need(not set(e) - {"id", "type", "t", "npc", "name", "zone", "inst", "instId"}, "A mob death has data it shouldn't.")
            for k in ("name", "zone", "inst"):
                need(e.get(k) is None or isinstance(e[k], str), f"A mob death has an invalid {k}.")
            need(e.get("instId") is None or (is_int(e["instId"]) and e["instId"] > 0), "A mob death has an invalid instance.")
            chars.add(character(db, db["guid"]))
            kills += 1
        elif via_wowhead:
            need(eid.startswith("wl:"), "An event doesn't belong to this file.")
            chars.add(e.get("char"))
        else:
            m = EVENT_ID.match(eid)
            need(m, "An event doesn't belong to a character.")
            chars.add(character(db, m.group(1)))
        need(eid not in ids, "Two events have the same id.")
        ids.add(eid)
        t = e.get("t")
        need(is_int(t) and MIN_TIME <= t <= time.time() + FUTURE_SLACK, "An event has a time that can't be right.")
        times.append(t)
        kinds[kind] = kinds.get(kind, 0) + 1
        if kind == "loot":
            need(e.get("src") in SOURCES, "A loot event has an unknown source.")
            need(e.get("npc") is None or (is_int(e["npc"]) and e["npc"] > 0), "A loot event has an invalid NPC ID.")
            need(e.get("obj") is None or (is_int(e["obj"]) and e["obj"] > 0), "A loot event has an invalid object ID.")
            need(is_int(e.get("copper", 0)) and 0 <= e.get("copper", 0) < 10 ** 10, "A loot event has invalid money.")
            for k in ("skill", "from"):
                need(e.get(k) is None or (is_int(e[k]) and e[k] > 0), f"A loot event has an invalid {k}.")
            corpses += e["src"] == "mob" and not e.get("how")
            for it in as_list(e.get("items")):
                need(isinstance(it, dict) and is_int(it.get("id")) and it["id"] > 0, "A looted item has no valid item ID.")
                need(is_int(it.get("count", 1)) and 0 < it.get("count", 1) < 10000, "A looted item has an invalid stack size.")
                need(it.get("q") is None or (is_int(it["q"]) and 0 <= it["q"] <= 8), "A looted item has an invalid quality.")
                items += 1
        elif kind == "kill" and e.get("hidden") is not None:  # a dungeon kill: the game hides what died
            need(e["hidden"] == 1 and e.get("npc") is None, "A kill has an invalid hidden mark.")
            kills += 1
        elif kind == "kill":
            need(is_int(e.get("npc")) and e["npc"] > 0, "A kill has an invalid NPC ID.")
            need(e.get("by") in KILLERS, "A kill has an unknown killer.")
            need(e.get("tap") in (None, 0, 1), "A kill has an invalid tag.")
            kills += 1
        elif kind == "boss":
            bosses += 1
        elif kind == "made":
            need(is_int(e.get("item")) and e["item"] > 0, "A crafted item has no valid item ID.")
            need(is_int(e.get("count", 1)) and 0 < e.get("count", 1) < 10000, "A crafted item has an invalid count.")
            need(e.get("spell") is None or (is_int(e["spell"]) and e["spell"] > 0), "A crafted item has an invalid recipe.")
        elif kind in ("got", "won"):
            need(is_int(e.get("item")) and e["item"] > 0, "A loot line has no valid item ID.")
    need(corpses or items or bosses or kills, "The file has no loot data yet.")
    snapshots = collection(db["collection"]) if db.get("collection") is not None else 0
    collected = looks(db["looks"]) if db.get("looks") is not None else 0
    if via_wowhead and converted_out:
        with open(converted_out, "w", encoding="utf-8") as f:
            f.write(to_lua(db))
    return {"format": db["format"], "characters": sorted(chars), "corpses": corpses, "items": items, "kills": kills,
            "bosses": bosses, "events": sum(kinds.values()), "eventTypes": kinds,
            "addons": [str(db.get("addon"))[:20]], "from": min(times), "to": max(times), "values": nodes,
            "skipped": db.get("skipped") or 0, "via": db.get("via"), "collection": snapshots, "looks": collected}


def main():
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT, MEMORY_LIMIT))
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_LIMIT, CPU_LIMIT))
    try:
        with open(sys.argv[1], "rb") as f:
            raw = f.read()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise Refused("This isn't a LootTracker Forever save file (it isn't text).")
        out = {"ok": True, "summary": summarize(text, sys.argv[2] if len(sys.argv) > 2 else None)}
        if out["summary"]["via"] == "wowhead":
            out["converted"] = True
    except Refused as e:
        out = {"ok": False, "error": str(e)}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
