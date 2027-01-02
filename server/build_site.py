#!/usr/bin/env python3
"""forever.lokiy.dev's data: every approved upload -> loot.json for site/index.html.

    python3 build_site.py [data dir] [output file]

Reads approved/<player>/*.lua.gz. Events are unique by id, so an event in two uploads counts once. Item names aren't
here: the page gets them from Wowhead by ID.

The drop rate basis is per kill (docs/FINDINGS.md): a kill is a looted corpse, or a kill that left nothing. Group kills
only count once looted: the rest may have gone to someone else, so "empty" can only be known playing alone. In dungeons
the game hides what died, so there it's per looted corpse; those hidden kills only add to each player's own count (five
players in one group would otherwise count each kill five times).

Gathering (skinning, nodes, fishing, pick pocketing, disenchanting) and crafting stay out of the drop rates: they get
their own sections.
"""
import collections
import glob
import gzip
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from luadata import Parser, as_list  # noqa: E402
from validate import character  # noqa: E402
import handed_out  # noqa: E402
import item_quality  # noqa: E402
import item_stats  # noqa: E402

DATA = sys.argv[1] if len(sys.argv) > 1 else "/home/lokiy/forever-data"
OUT = sys.argv[2] if len(sys.argv) > 2 else "/var/www/forever/loot.json"

SKILLS = {8613: "Skinning", 2575: "Mining", 2366: "Herbalism", 921: "Pick Pocketing", 7620: "Fishing",
          13262: "Disenchanting"}
FISHING_BOBBER = 35591
DISENCHANT = 13262
RUN_GAP = 3600  # an hour without anything in the instance starts a new run
RUN_SLACK = 120  # a record this close before or after a run still belongs to it
GOT_MATCH = 5  # the same loot chat line seen by two uploaders in a group: this many seconds apart at most
RECENT_GREENS = 300  # the Overview's recent drops: every blue and better, and this many of the newest greens
# Qualities of items the uploads don't say (seen only in other players' loot lines): item_quality.py's cache
QUALITY = {}
# What a disenchant can give tells what can't have gone in: only green gear gives dust and essences, never a crystal.
# (Malleable Essence of Nature, 274030, is Forever's own and comes from epics.)
GREEN_ONLY = {10940, 11083, 11137, 11176, 16204,  # Strange, Soul, Vision, Dream, Illusion Dust
              10938, 10939, 10998, 11082, 11134, 11135, 11174, 11175, 16202, 16203}  # Magic ... Eternal Essence
CRYSTAL = 20725
QUEST_LINES = {"Quest Item", "This Item Begins a Quest"}  # in an item's Wowhead tooltip
# Battlegrounds by instance ID: Alterac Valley, Warsong Gulch, Arathi Basin and Forever's own Darkspear Islands. Left out of the site (Lokiy, 2026-11-22:
# a tab of their own only if they have loot). Their kills are players, their only loot a little copper, and the Marks
# of Honor arrive as "You create:", so the addon saves them as crafting.
BATTLEGROUNDS = {30, 489, 529, 2997}
# What was looted in these still counts, as in an open-world place: no instance, no runs (Lokiy asked only for Darkspear
# Islands to go from the instance list, 2027-01-02)
BATTLEGROUND_LOOT = {2997}
# Combat log deaths (TODO 8) matched to the addon's records: an addon kill of the same mob within KILL_MATCH seconds,
# or a looted corpse with no kill event up to LOOT_MATCH seconds after the death, is the same mob
KILL_MATCH = 10
LOOT_MATCH = 300
# Dungeons whose parts are run on their own, shown as an instance each (Lokiy, 2026-12-22): instance ID ->
# {part's name: its bosses' encounter IDs}. An encounter not listed here says nothing about the part
SIDES = {
    329: {"Stratholme (Live)": {472, 473, 474, 475, 476, 477, 478, 2796, 2797, 2799},
          "Stratholme (Undead)": {479, 480, 481, 482, 483, 484, 2795, 2800}},
    229: {"Lower Blackrock Spire": {267, 268, 269, 270, 271, 272, 273, 274, 275},
          "Upper Blackrock Spire": {3062, 3063, 3068, 3069, 3070}},
    189: {"Scarlet Monastery (Graveyard)": {444, 2779}, "Scarlet Monastery (Library)": {446, 447},
          "Scarlet Monastery (Armory)": {448}, "Scarlet Monastery (Cathedral)": {449, 450}},
}
DETOUR = {329, 229}  # here one boss of the other side is a detour, not a second part; a Scarlet Monastery wing can be one boss
# Stratholme: whatever comes after Balnazzar is the undead side, except the tier 0.5 bosses summoned there (Lokiy,
# 2026-12-22). The game names neither them nor their chest (five times in the uploads by 2027-01-01): what shows them is
# the chat line of the one item their chest gives (Wowhead: object 181083). NPC, chest and name stay in case they show up
BALNAZZAR, BALNAZZAR_NPC = 478, 10812  # his corpse is Grand Crusader Dathrohan's
TIER05_NPCS, TIER05_CHEST, TIER05_NAMES = {16101, 16102}, 181083, ("Jarien", "Sothos")
TIER05_ITEMS = frozenset({22301, 22327, 22328, 22329, 22334})
BOSS_ADDS = 5  # kills up to this many seconds after a boss belong to its fight
HOME = {enc: side for sides in SIDES.values() for side, encs in sides.items() for enc in encs}
SIDES_OF = {iid: set().union(*sides.values()) for iid, sides in SIDES.items()}


def char_info(db, guid):
    """Class and faction of a character in the file, when it says."""
    chars = db.get("chars") if isinstance(db.get("chars"), dict) else {}
    c = chars.get(guid) or (db if guid == db.get("guid") else None)
    if not isinstance(c, dict):
        return {}
    return {k: c[k] for k in ("class", "faction") if isinstance(c.get(k), str)}


def load_json(name):
    """A cache in the data folder; {} when there is none yet."""
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def qualities(evs):
    """{item id: quality}, from the lookups and the loot windows"""
    out = {i: v[1] for i, v in ((int(k), v) for k, v in load_json("item-names.json").items()) if v and v[1] is not None}
    out.update((i, q) for i, q in item_quality.load(os.path.join(DATA, "quality.json")).items() if q is not None)
    for e in evs:
        if e["type"] == "loot":
            out.update((i["id"], i["q"]) for i in as_list(e.get("items")) if i.get("q") is not None)
    return out


def drop_wrong_disenchants(evs):
    """Addons before 0.7.3 took the last bag item clicked before a disenchant finished for the one that went in, which a
    click during the cast made wrong (Linen Cloth). An item that can't have been disenchanted becomes "not recorded":
    grey or white, no equipment slot in its Wowhead tooltip, or materials its quality never gives. What isn't known
    (quality, tooltip) doesn't count against it. The uploads themselves stay as they are."""
    des = [e for e in evs if e["type"] == "loot" and e.get("skill") == DISENCHANT and e.get("from")]
    if not des:
        return
    quality = qualities(evs)
    details = load_json("wowhead-details.json").get("item", {})
    gear = {}
    for e in des:
        iid = e["from"]
        if iid not in gear:
            lns = item_stats.lines((details.get(str(iid)) or {}).get("h"))
            gear[iid] = not lns or bool(item_stats.slot_of(lns))
        q, gave = quality.get(iid), {i["id"] for i in as_list(e.get("items"))}
        if not gear[iid] or q is not None and (q < 2 or q > 2 and gave & GREEN_ONLY or q == 2 and CRYSTAL in gave):
            del e["from"]


def events(info=None):
    """{id: event} over all approved uploads, each with its uploader. Fills info with each uploader's class / faction."""
    out = {}
    info = {} if info is None else info
    for path in sorted(glob.glob(os.path.join(DATA, "approved", "*", "*.lua.gz"))):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            db = Parser(f.read()).parse_file()["LootTrackerForeverDB"]
        for e in as_list(db.get("events")):
            if e.get("instId") in BATTLEGROUNDS:
                if e["instId"] not in BATTLEGROUND_LOOT or e["type"] not in ("loot", "got", "won"):
                    continue
                for f in ("inst", "instId", "diff"):
                    e.pop(f, None)
            guid = e["id"].rsplit(":", 1)[0]
            if db.get("via") == "combatlog":  # its event ids are the mobs' GUIDs: the uploader is the file's character
                guid = db.get("guid")
            e["uploader"] = e.get("char") or character(db, guid)
            e["wowhead"] = db.get("via") == "wowhead"
            if not e["wowhead"]:
                info.setdefault(e["uploader"], {}).update(char_info(db, guid))
            out.setdefault(e["id"], e)
    # Addon 0.5.0 called a corpse opened within seconds of a disenchant part of it, often twice (fixed in 0.5.1):
    # that is a normal corpse, recorded once
    again = {(e["uploader"], e.get("npc"), e.get("g")) for e in out.values()
             if e["type"] == "loot" and e.get("src") == "mob" and not e.get("how")}
    for k, e in sorted(out.items(), key=lambda kv: kv[1]["t"]):
        if e["type"] == "loot" and e.get("skill") == DISENCHANT and e.get("src") == "mob":
            key = (e["uploader"], e.get("npc"), e.get("g"))
            if key in again:
                del out[k]
                continue
            again.add(key)
            for f in ("how", "skill", "from"):
                e.pop(f, None)
    # Our addon and Wowhead's see the same corpses: for a character's day, the addon's record wins
    days = {(e["uploader"], e["t"] // 86400) for e in out.values() if not e["wowhead"] and e["type"] == "loot"}
    out = {k: e for k, e in out.items() if not (e["wowhead"] and (e["uploader"], e["t"] // 86400) in days)}
    drop_wrong_disenchants(out.values())
    return out


def is_empty_kill(e):
    """A kill worth counting with no loot event: solo, not ours to doubt, and nothing left on the corpse."""
    if e.get("by") == "party" or e.get("grp") or e.get("left") or e.get("tap") == 0:
        return False
    return e.get("tap") == 1 or e.get("xp") == 1


def gather_kind(e):
    """(skill, source key, source) of a gather. Files before 0.5.0 don't say the skill: guessed from the source."""
    skill = SKILLS.get(e.get("skill"))
    if not skill:
        if e.get("obj") == FISHING_BOBBER:
            skill = "Fishing"
        elif e.get("src") == "object":
            skill = "Herbalism or Mining"
        elif e.get("src") == "mob":
            skill = "Skinning or Pick Pocketing"
        else:
            skill = "Disenchanting"
    if skill == "Fishing":  # what bites depends on the water, not the bobber
        place = e.get("inst") or e.get("zone") or "Unknown"
        return skill, ("zone", place), {"kind": "zone", "name": place}
    if e.get("src") == "object" and e.get("obj"):
        return skill, ("object", e["obj"]), {"kind": "object", "id": e["obj"]}
    if e.get("src") == "mob" and e.get("npc"):
        return skill, ("npc", e["npc"]), {"kind": "npc", "id": e["npc"], "name": e.get("name")}
    if skill == "Disenchanting":  # one row; which items went in is its own list
        return skill, ("items",), {"kind": "items"}
    return skill, ("unknown",), {"kind": "unknown"}


def split_repeats(evs):
    """One character's records in an instance without a long break, cut into runs: a boss that dies again means a reset.
    The new run starts after the longest pause between its two kills, so the trash before the boss goes with it; not at
    a pause that would put a boss into the new run twice."""
    boss = [e.get("encounter") if e["type"] == "boss" and e.get("ok") == 1 else None for e in evs]
    runs, start, seen = [], 0, {}
    for i, enc in enumerate(boss):
        if enc is None:
            continue
        if enc in seen:
            again = next((k for k in range(i + 1, len(evs)) if boss[k] == enc), len(evs))
            later, best = set(boss[i:again]) - {None}, (evs[i]["t"] - evs[i - 1]["t"], i)
            for k in range(i - 1, seen[enc], -1):
                if boss[k] in later:
                    break
                best = max(best, (evs[k]["t"] - evs[k - 1]["t"], k))
            runs.append(evs[start:best[1]])
            start = best[1]
            seen = {boss[k]: k for k in range(start, i) if boss[k] is not None}
        seen[enc] = i
    return runs + [evs[start:]]


def count_runs(evs):
    """{instance: [[start, end, {characters}], ...]} by start. A character's run ends after an hour away, or when a boss
    it already killed dies again (a reset and a quick run); group members' runs that overlap are one run. Records
    split_sides has already put in a run ("part") stay in it."""
    spans = {}
    for e in evs:
        if not e.get("inst"):
            continue
        s = spans.setdefault((e["inst"], e["uploader"]), [])
        if s and e["t"] - s[-1][-1]["t"] <= RUN_GAP and e.get("part") == s[-1][-1].get("part"):
            s[-1].append(e)
        else:
            s.append([e])
    by_inst = {}
    for (inst, who), s in spans.items():
        mine = [r for x in s for r in ([x] if x[0].get("part") else split_repeats(x))]
        for r, after in zip(mine, mine[1:] + [None]):
            # the boss's own kill line comes the same second: it belongs to the new run
            end = min(r[-1]["t"], after[0]["t"] - 1) if after else r[-1]["t"]
            by_inst.setdefault(inst, []).append((r[0]["t"], end, who))
    out = {}
    for inst, s in by_inst.items():
        s.sort()
        runs = out[inst] = []
        for a, b, who in s:
            if runs and a <= runs[-1][1]:
                runs[-1][1] = max(runs[-1][1], b)
                runs[-1][2].add(who)
            else:
                runs.append([a, b, {who}])
    return out


def run_of(runs, t):
    """The run (from count_runs) that time t belongs to: inside it, or up to RUN_SLACK either side (a combat log death
    comes a few seconds before the addon's first record of a run)."""
    best = None
    for r in runs:
        if r[0] - RUN_SLACK <= t <= r[1] + RUN_SLACK:
            best = r
            if r[0] <= t <= r[1]:
                return r
    return best


def side_parts(iid, evs):
    """[(from time, part's name)] of one run (its records by time) through a dungeon with parts, by the bosses fought. A
    run that did more than one is cut at the longest pause between the last boss of one and the first of the next.
    [] = no known boss."""
    fights = [(e["t"], e["encounter"], HOME[e["encounter"]]) for e in evs if e["type"] == "boss" and e.get("encounter") in SIDES_OF[iid]]
    if not fights:
        return []
    if iid in DETOUR:  # Magistrate Barthilas on the way through the live side doesn't make it an undead run
        count = collections.Counter(side for _, side in {(enc, side) for _, enc, side in fights})
        if max(count.values()) > 1:
            fights = [f for f in fights if count[f[2]] > 1]
    parts = [(0, fights[0][2])]
    done = max((e["t"] for e in evs if e.get("encounter") == BALNAZZAR and e.get("ok") == 1), default=None)
    for (a, _, side), (b, _, after) in zip(fights, fights[1:]):
        if side != after and (done is None or b <= done):
            between = sorted({a, b, *(e["t"] for e in evs if a <= e["t"] <= b)})
            parts.append((max(zip(between, between[1:]), key=lambda p: p[1] - p[0], default=(a, b))[1], after))
    if done is not None:
        done = max([done] + [e["t"] for e in evs if e.get("npc") in TIER05_NPCS | {BALNAZZAR_NPC} or e.get("obj") == TIER05_CHEST
                             or (e["type"] == "got" and e.get("item") in TIER05_ITEMS)
                             or (e["type"] == "boss" and any(n in str(e.get("name")) for n in TIER05_NAMES))])
        kill = next((e["t"] for e in evs if e["type"] in ("kill", "death", "boss") and e["t"] > done + BOSS_ADDS), None)
        if kill is not None:
            parts.append((kill, HOME[484]))
    return parts


def split_sides(evs, deaths):
    """Renames the instance of every record from a dungeon with parts (SIDES) to the part it was in, so each gets its own
    runs, loot, mobs and bosses. A run without any known boss keeps the dungeon's own name."""
    for iid in SIDES:
        here = [e for e in evs if e.get("inst") and e.get("instId") == iid]
        for name, runs in count_runs(here).items():
            mine = [e for e in here if e["inst"] == name] + [d for d in deaths if d.get("inst") == name]
            of = [(e, run_of(runs, e["t"])) for e in sorted(mine, key=lambda e: e["t"])]
            for run in runs:
                own = [e for e, r in of if r is run]
                parts = side_parts(iid, own)
                for e in own:
                    n, side = max(((n, side) for n, (t, side) in enumerate(parts) if t <= e["t"]), default=(0, name))
                    e["inst"], e["part"] = side, f"{iid}:{run[0]}:{n}"


def disenchant_links(evs):
    """{(who, item): [(time received, [{id, count}])]}: a loot chat line of the uploader's own, linked to their later
    disenchant of that item (Lokiy, 2026-12-30: "disenchanted into ..." in Who got what). The disenchant names its item
    (the bag item clicked just before the cast), so this is exact, not a guess by time. Each disenchant takes the
    newest unlinked line of the same item before it; an item received twice and disenchanted once marks the newer."""
    lines = {}  # (uploader, item) -> [got events]
    for e in evs:
        if e["type"] in ("got", "won") and e.get("item") and e.get("who") == e["uploader"].split("-")[0]:
            lines.setdefault((e["uploader"], e["item"]), []).append(e)
    out, used = {}, set()
    for d in evs:
        if not (d["type"] == "loot" and d.get("skill") == DISENCHANT and d.get("from")):
            continue
        before = [g for g in lines.get((d["uploader"], d["from"]), ()) if g["t"] <= d["t"] and id(g) not in used]
        if not before:
            continue
        g = before[-1]
        used.add(id(g))
        gave = [{"id": i["id"], "count": i.get("count", 1)} for i in as_list(d.get("items"))]
        out.setdefault((g["who"], g["item"]), []).append((g["t"], gave))
    return out


def de_of(links, e):
    """What the item of loot chat line e was disenchanted into, if it was: [{id, count}] or None."""
    for t, gave in links.get((e["who"], e["item"]), ()):
        if abs(t - e["t"]) <= GOT_MATCH:
            return gave
    return None


def run_list(runs, evs, deaths, mobs, items, links=None):
    """Each run's own numbers for the Instances tab: its time, characters, bosses, kills, gold and loot. Kills are its
    looted corpses plus its combat log deaths the addon had no record of, as for the whole instance. "got" is who
    received what, from the loot chat lines ("Osqq receives loot: [item]"): everyone in the group, not only the
    uploader, so a raid shows who got each drop. Two uploaders in one group see the same line: counted once.
    "de": the uploader's disenchants during the run (id = the item that went in, 0 = not recorded). What they gave is in
    "got" too, so the page can leave out the item that is gone when it adds up what the run was worth."""
    out = {}
    for inst, rs in runs.items():
        for r in rs:
            out[id(r)] = {"start": r[0], "secs": r[1] - r[0], "chars": sorted(r[2]), "bosses": [], "wipes": 0,
                          "corpses": 0, "kills": 0, "copper": 0, "items": {}, "mobs": {}, "got": [], "de": []}
    counted, lines = set(), {}

    def mob_kill(run, npc, name):
        m = run["mobs"].setdefault(npc, {"id": npc, "name": None, "kills": 0})
        m["name"] = m["name"] or name or (mobs[npc]["name"] if npc in mobs else None)
        m["kills"] += 1
        run["kills"] += 1

    for e in evs:
        r = run_of(runs.get(e.get("inst"), ()), e["t"]) if e.get("inst") else None
        if not r:
            continue
        run = out[id(r)]
        if e["type"] == "boss":
            if e.get("ok") == 1:
                run["bosses"].append(e.get("name"))
            else:
                run["wipes"] += 1
        if e["type"] in ("got", "won") and e.get("item") and e.get("who"):
            key = (id(r), e["who"], e["item"], e.get("count", 1))
            if any(abs(e["t"] - t) <= GOT_MATCH for t in lines.get(key, ())):
                continue
            lines.setdefault(key, []).append(e["t"])
            run["got"].append({"id": e["item"], "q": items[e["item"]]["q"] if e["item"] in items else QUALITY.get(e["item"]),
                               "count": e.get("count") or 1, "who": e["who"], "t": e["t"]})
            gave = de_of(links or {}, e)
            if gave:
                run["got"][-1]["deInto"] = gave
        if e["type"] == "loot" and e.get("how") and e.get("skill") == DISENCHANT:
            run["de"].append({"id": e.get("from") or 0, "got": [{"id": i["id"], "count": i.get("count", 1)} for i in as_list(e.get("items"))]})
        if e["type"] != "loot" or e.get("how"):
            continue
        run["copper"] += e.get("copper", 0)
        if e.get("src") == "mob":
            key = (e.get("npc"), e.get("g")) if e.get("g") else id(e)
            if key not in counted:
                counted.add(key)
                run["corpses"] += 1
                if e.get("npc"):
                    mob_kill(run, e["npc"], e.get("name"))
                else:
                    run["kills"] += 1
        for it in as_list(e.get("items")):
            d = run["items"].setdefault(it["id"], {"id": it["id"], "q": it.get("q"), "count": 0})
            d["count"] += it.get("count", 1)
    for d in deaths:
        r = run_of(runs.get(d.get("inst"), ()), d["t"]) if d.get("inst") else None
        if r:
            mob_kill(out[id(r)], d["npc"], d.get("name"))
    result = {}
    for inst, rs in runs.items():
        lst = result[inst] = []
        for r in sorted(rs, key=lambda r: -r[0]):
            run = out[id(r)]
            run["items"] = sorted(run["items"].values(), key=lambda d: (-(d["q"] or 0), -d["count"]))
            run["mobs"] = sorted(run["mobs"].values(), key=lambda m: -m["kills"])
            lst.append(run)
    return result


def match_deaths(deaths, evs):
    """Combat log deaths the addon has no record of: ({npc: n}, {(instance, npc): n}, [deaths]). Each addon kill (not hidden) and
    each looted corpse without a kill event can stand for one death of the same mob nearby in time."""
    killed = {(e["npc"], e.get("g")) for e in evs if e["type"] == "kill" and e.get("npc")}
    slots, used = {}, set()
    for e in evs:
        if not e.get("npc"):
            continue
        if e["type"] == "kill" and not e.get("hidden"):
            slots.setdefault(e["npc"], []).append((e["t"] - KILL_MATCH, e["t"] + KILL_MATCH, id(e)))
        elif (e["type"] == "loot" and e.get("src") == "mob" and not e.get("how") and (e["npc"], e.get("g")) not in killed
              and (e["npc"], e.get("g")) not in used):
            used.add((e["npc"], e.get("g")))  # a corpse looted twice is one mob
            slots.setdefault(e["npc"], []).append((e["t"] - LOOT_MATCH, e["t"] + KILL_MATCH, id(e)))
    extra, inst_extra, taken, left = {}, {}, set(), []
    for d in sorted(deaths, key=lambda d: d["t"]):
        # the free slot that closes first, so a later death still finds one
        free = [s for s in slots.get(d["npc"], ()) if s[2] not in taken and s[0] <= d["t"] <= s[1]]
        if free:
            taken.add(min(free, key=lambda s: s[1])[2])
            continue
        left.append(d)
        extra[d["npc"]] = extra.get(d["npc"], 0) + 1
        if d.get("inst"):
            key = (d["inst"], d["npc"])
            inst_extra[key] = inst_extra.get(key, 0) + 1
    return extra, inst_extra, left


def recent_drops(evs, items, mobs, links=None):
    """The Overview's drop feed, newest first: who received what, from the loot chat lines (everyone in the group),
    each line once however many uploaders saw it. Wowhead Looter uploads have no such lines: their looted items count
    as the uploader's. A line of the uploader's own gets the mob from their loot window a few seconds around it."""
    def q_of(iid, q=None):
        return q if q is not None else items[iid]["q"] if iid in items and items[iid]["q"] is not None else QUALITY.get(iid)

    own = {}  # (uploader, item) -> [(t, npc)] from the uploader's own loot windows
    for e in evs:
        if e["type"] == "loot" and not e.get("how") and e.get("src") == "mob" and e.get("npc"):
            for it in as_list(e.get("items")):
                own.setdefault((e["uploader"], it["id"]), []).append((e["t"], e["npc"]))
    out, lines = [], {}
    for e in evs:
        if e["type"] in ("got", "won") and e.get("item") and e.get("who"):
            key = (e["who"], e["item"], e.get("count", 1))
            if any(abs(e["t"] - t) <= GOT_MATCH for t in lines.get(key, ())):
                continue
            lines.setdefault(key, []).append(e["t"])
            drops = [(e["item"], e.get("count") or 1, None)]
            who, gave = e["who"], de_of(links or {}, e)
            if who == e["uploader"].split("-")[0]:
                near = [n for t, n in own.get((e["uploader"], e["item"]), ()) if abs(t - e["t"]) <= LOOT_MATCH]
                drops = [(e["item"], e.get("count") or 1, near[0] if near else None)]
        elif e["type"] == "loot" and e.get("wowhead") and not e.get("how"):
            who, gave = e["uploader"].split("-")[0], None
            drops = [(it["id"], it.get("count", 1), e.get("npc")) for it in as_list(e.get("items"))]
        else:
            continue
        for iid, n, npc in drops:
            q = q_of(iid)
            if q is None or q < 2:
                continue
            d = {"id": iid, "q": q, "count": n, "who": who, "t": e["t"], "place": e.get("inst") or e.get("zone"),
                 "inst": bool(e.get("inst"))}
            if npc:
                d["npc"], d["npcName"] = npc, mobs[npc]["name"] if npc in mobs else None
            if gave:
                d["deInto"] = gave
            out.append(d)
    out.sort(key=lambda d: -d["t"])
    greens = [d for d in out if d["q"] == 2][:RECENT_GREENS]
    keep = {id(d) for d in greens}
    return [d for d in out if d["q"] >= 3 or id(d) in keep]


def build(evs, info=None):
    info = info or {}
    mobs, items, zones, bosses, players = {}, {}, {}, {}, {}
    instances, gathers, crafts = {}, {}, {}
    totals = {"kills": 0, "corpses": 0, "objects": 0, "gathered": 0, "items": 0, "copper": 0, "bossKills": 0,
              "crafted": 0}

    def mob(npc, name):
        m = mobs.setdefault(npc, {"id": npc, "name": name, "kills": 0, "corpses": 0, "empty": 0, "copper": 0, "drops": {}})
        m["name"] = m["name"] or name
        return m

    def instance(name):
        return instances.setdefault(name, {"name": name, "runs": 0, "corpses": 0, "items": 0, "copper": 0, "chests": 0,
                                           "mobs": {}, "drops": {}, "bosses": []})

    # Mob deaths from combat logs: kills only (no loot, not a player's own kill count), matched to the addon below.
    # Their instance gets the name the addon uses for that instance ID (the log names sub-zones too: "Atal'Byzal").
    deaths = [e for e in evs if e["type"] == "death"]
    evs = [e for e in evs if e["type"] != "death"]
    inst_name = {}
    for (iid, name), _ in collections.Counter((e.get("instId"), e["inst"]) for e in evs
                                              if e.get("inst") and e.get("instId")).most_common():
        inst_name.setdefault(iid, name)
    for d in deaths:
        if d.get("instId") in inst_name:
            d["inst"] = inst_name[d["instId"]]
    split_sides(evs, deaths)
    # Items handed out before the uploader opened the boss's corpse: the chat line gets e["drop"] (also read by build_db.py)
    wow = load_json("wowhead-details.json")
    names = {int(k): v for k, v in wow.get("npc", {}).items() if v}
    names.update((e["npc"], e["name"]) for e in deaths + evs if e.get("npc") and e.get("name"))
    quality_of = qualities(evs)
    tips = {}

    def tip(iid):
        if iid not in tips:
            tips[iid] = item_stats.lines((wow.get("item", {}).get(str(iid)) or {}).get("h"))
        return tips[iid]

    def personal(iid):  # everybody in the group gets their own copy: a quest item, and only one each
        return "Unique" in tip(iid) and not QUEST_LINES.isdisjoint(tip(iid))

    boss_kills = handed_out.mark(evs, names, quality_of, lambda iid: "Crafting Reagent" in tip(iid), TIER05_ITEMS, personal)

    # The same corpse can be looted twice (a reload, two group members): one kill, everything it dropped
    looted = {(e["npc"], e["g"]) for e in evs if e["type"] == "loot" and e.get("npc") and e.get("g") and not e.get("how")}
    # A corpse looted with no kill record (someone else's killing blow, or none) is a kill for its looter too, in the
    # open world (Lokiy, 2026-11-29); in dungeons every kill is already in the player's count, hidden
    killed = {(e["npc"], e.get("g")) for e in evs if e["type"] == "kill" and e.get("npc")}
    counted, dropped = set(), set()
    for e in evs:
        p = players.setdefault(e["uploader"], {"name": e["uploader"], **info.get(e["uploader"], {}), "kills": 0,
                                               "corpses": 0, "copper": 0, "gathers": 0, "crafts": 0,
                                               "loot": {}, "gathered": {}, "made": {}})
        if e["type"] == "made":
            c = crafts.setdefault(e["item"], {"id": e["item"], "times": 0, "count": 0, "spell": None, "by": set()})
            c["times"] += 1
            c["count"] += e.get("count", 1)
            c["spell"] = c["spell"] or e.get("spell")
            c["by"].add(e["uploader"])
            p["crafts"] += 1
            p["made"][e["item"]] = p["made"].get(e["item"], 0) + e.get("count", 1)
            totals["crafted"] += e.get("count", 1)
            continue
        if e["type"] == "kill":
            p["kills"] += 1
            if e.get("hidden"):
                continue
        if e["type"] == "boss":
            b = bosses.setdefault(e.get("encounter"), {"encounter": e.get("encounter"), "name": e.get("name"),
                                                       "inst": e.get("inst"), "kills": 0, "wipes": 0, "bestSecs": None})
            if e.get("ok") == 1:
                b["kills"] += 1
                totals["bossKills"] += 1
                if e.get("secs") and (b["bestSecs"] is None or e["secs"] < b["bestSecs"]):
                    b["bestSecs"] = e["secs"]
            else:
                b["wipes"] += 1
        if e["type"] == "kill" and (e["npc"], e.get("g")) not in looted and is_empty_kill(e):
            m = mob(e["npc"], e.get("name"))
            m["empty"] += 1
            m["kills"] += 1
            totals["kills"] += 1
        if e["type"] != "loot":
            continue
        place = e.get("inst") or e.get("zone") or "Unknown"
        z = zones.setdefault(place, {"name": place, "instance": bool(e.get("inst")), "corpses": 0, "items": 0, "copper": 0})
        ins = instance(e["inst"]) if e.get("inst") else None
        copper = e.get("copper", 0)
        if e.get("how"):  # skinning, pick pocketing, fishing, nodes, disenchanting: yours, but not what the mob dropped
            totals["gathered"] += 1
            p["gathers"] += 1
            skill, key, source = gather_kind(e)
            g = gathers.setdefault((skill, key), {"skill": skill, "source": source, "times": 0, "copper": 0, "items": {}})
            g["times"] += 1
            g["copper"] += copper
            if skill == "Disenchanting":  # per item disenchanted (0 = not recorded, before 0.5.0): times, what it gave
                f = g.setdefault("from", {}).setdefault(e.get("from") or 0, {"id": e.get("from") or 0, "times": 0, "got": {}})
                f["times"] += 1
                for it in as_list(e.get("items")):
                    f["got"][it["id"]] = f["got"].get(it["id"], 0) + it.get("count", 1)
            for it in as_list(e.get("items")):
                p["gathered"][it["id"]] = p["gathered"].get(it["id"], 0) + it.get("count", 1)
                items.setdefault(it["id"], {"id": it["id"], "q": it.get("q"), "times": 0, "count": 0, "mobs": {}})
                d = g["items"].setdefault(it["id"], {"id": it["id"], "q": it.get("q"), "times": 0, "count": 0})
                d["times"] += 1
                d["count"] += it.get("count", 1)
            continue
        z["copper"] += copper
        p["copper"] += copper
        totals["copper"] += copper
        if ins:
            ins["copper"] += copper
        m = None
        if e.get("src") == "mob":
            key = (e.get("npc"), e.get("g")) if e.get("g") else id(e)
            fresh = key not in counted
            counted.add(key)
            if fresh:
                z["corpses"] += 1
                p["corpses"] += 1
                if not ins and e.get("g") and key not in killed:
                    p["kills"] += 1
                totals["corpses"] += 1
                totals["kills"] += 1
                if ins:
                    ins["corpses"] += 1
            if e.get("npc"):
                m = mob(e["npc"], e.get("name"))
                if fresh:
                    m["corpses"] += 1
                    m["kills"] += 1
                    if ins:
                        im = ins["mobs"].setdefault(e["npc"], {"id": e["npc"], "name": None, "corpses": 0})
                        im["corpses"] += 1
                m["copper"] += copper
        else:
            totals["objects"] += 1
            if ins and e.get("src") == "object":
                ins["chests"] += 1
        for it in as_list(e.get("items")):
            iid, n = it["id"], it.get("count", 1)
            if m and (key, iid) in dropped and personal(iid):
                continue  # two uploaders each saw their own copy in the same corpse
            z["items"] += 1
            totals["items"] += 1
            i = items.setdefault(iid, {"id": iid, "q": it.get("q"), "times": 0, "count": 0, "mobs": {}})
            if i["q"] is None:  # Wowhead files don't say an item's quality; a later record may
                i["q"] = it.get("q")
            i["times"] += 1
            i["count"] += n
            p["loot"][iid] = p["loot"].get(iid, 0) + n
            if ins:
                ins["items"] += 1
                # every item looted there, each quality (the page filters): times looted, how many, a mob it came from
                d = ins["drops"].setdefault(iid, {"id": iid, "q": it.get("q"), "times": 0, "count": 0, "npc": None})
                d["times"] += 1
                d["count"] += n
                d["npc"] = d["npc"] or e.get("npc")
            if m:
                d = m["drops"].setdefault(iid, {"id": iid, "q": it.get("q"), "times": 0, "count": 0})
                d["count"] += n
                if (key, iid) not in dropped:  # two of an item on one corpse: one kill that dropped it, or it passes 100%
                    dropped.add((key, iid))
                    d["times"] += 1
                    i["mobs"][e["npc"]] = i["mobs"].get(e["npc"], 0) + 1
    # A boss whose corpse nobody in the uploads opened was still killed: without it, what the chat shows of it would be
    # drops from no kill
    unopened = collections.Counter(b["npc"] for b in boss_kills if b["npc"] and not b["opened"])
    for b in boss_kills:
        if b["npc"]:
            mob(b["npc"], names.get(b["npc"]))  # the loot window has no names
    for npc, n in unopened.items():
        mob(npc, None)["kills"] += n
        totals["kills"] += n
    for e in evs:
        d = e.get("drop")
        if not d or d.get("copy"):
            continue
        iid, n, npc = e["item"], e.get("count") or 1, d["npc"]
        q = quality_of[iid]
        i = items.setdefault(iid, {"id": iid, "q": q, "times": 0, "count": 0, "mobs": {}})
        q = i["q"] if i["q"] is not None else q
        place = d.get("inst") or e["inst"]
        ins = instance(place)
        rows = [i, ins["drops"].setdefault(iid, {"id": iid, "q": q, "times": 0, "count": 0, "npc": None})]
        rows[1]["npc"] = rows[1]["npc"] or npc
        ins["items"] += 1
        totals["items"] += 1
        if place in zones:
            zones[place]["items"] += 1
        for row in rows:
            row["times"] += 1
            row["count"] += n
        if npc:
            m = mob(npc, names.get(npc))["drops"].setdefault(iid, {"id": iid, "q": q, "times": 0, "count": 0})
            m["count"] += n
            if ((npc, d["g"]), iid) not in dropped:
                dropped.add(((npc, d["g"]), iid))
                m["times"] += 1
                i["mobs"][npc] = i["mobs"].get(npc, 0) + 1
            if not d["sure"]:
                m["assumed"] = m.get("assumed", 0) + 1
    # Every kill seen, each corpse once (Lokiy, 2026-11-22): also group kills nobody in the uploads looted, and mobs that
    # never drop anything. Rates stay per "kills" (looted corpses + solo kills that left nothing); hidden dungeon kills
    # have no mob, so they stay out of this too.
    seen = {}
    for e in evs:
        if e.get("npc") and ((e["type"] == "kill" and not e.get("hidden"))
                             or (e["type"] == "loot" and e.get("src") == "mob" and not e.get("how"))):
            seen.setdefault(e["npc"], set()).add(e.get("g") or id(e))
            mob(e["npc"], e.get("name"))
    # A combat log death the addon already has (its kill, or a looted corpse it has no kill for) is counted once; the
    # rest (dungeon mobs above all, where the addon can't see what died) add to the mob's kills and its instance's
    extra, inst_extra, unmatched = match_deaths(deaths, evs)
    for d in deaths:
        mob(d["npc"], d.get("name"))
        if d.get("inst"):
            instance(d["inst"])["mobs"].setdefault(d["npc"], {"id": d["npc"], "name": None, "corpses": 0})
    for m in mobs.values():
        m["seen"] = max(len(seen.get(m["id"], ())), m["kills"]) + extra.get(m["id"], 0)
    totals["seen"] = sum(m["seen"] for m in mobs.values())
    totals["logDeaths"] = len(deaths)
    for m in mobs.values():
        m["drops"] = sorted(m["drops"].values(), key=lambda d: (-(d["q"] or 0), -d["times"]))
    for i in items.values():
        i["mobs"] = [{"id": n, "name": mobs[n]["name"], "times": t, "kills": mobs[n]["kills"]}
                     for n, t in sorted(i["mobs"].items(), key=lambda kv: -kv[1])]

    def quality(k):
        return (items[k]["q"] if k in items else None) or 0

    for p in players.values():
        for part in ("loot", "gathered", "made"):
            p[part] = [{"id": k, "count": v, "q": items[k]["q"] if k in items else None}
                       for k, v in sorted(p[part].items(), key=lambda kv: (-quality(kv[0]), -kv[1]))]
        p["items"] = len({i["id"] for part in ("loot", "gathered", "made") for i in p[part]})
    runs = count_runs(evs)
    for i in items.values():
        if i["q"] is None:
            i["q"] = QUALITY.get(i["id"])
    links = disenchant_links(evs)
    run_info = run_list(runs, evs, unmatched, mobs, items, links)
    for b in bosses.values():
        if HOME.get(b["encounter"]) in run_info:  # its own side, also when a run on the other side killed it
            b["inst"] = HOME[b["encounter"]]
        if b["inst"]:
            instance(b["inst"])["bosses"].append(b)
    for ins in instances.values():
        ins["runList"] = run_info.get(ins["name"], [])
        ins["runs"] = len(ins["runList"])
        timed = [r["secs"] for r in ins["runList"] if r["secs"] > 0]
        ins["avgSecs"] = round(sum(timed) / len(timed)) if timed else None
        ins["last"] = ins["runList"][0]["start"] if ins["runList"] else None
        for im in ins["mobs"].values():
            im["name"] = mobs[im["id"]]["name"] if im["id"] in mobs else None
            im["kills"] = im["corpses"] + inst_extra.get((ins["name"], im["id"]), 0)
        ins["mobs"] = sorted(ins["mobs"].values(), key=lambda m: (-m["kills"], -m["corpses"]))
        ins["kills"] = sum(im["kills"] for im in ins["mobs"])
        ins["drops"] = [dict(d, npcName=mobs[d["npc"]]["name"] if d["npc"] in mobs else None)
                        for d in sorted(ins["drops"].values(), key=lambda d: (-(d["q"] or 0), -d["times"]))]
        ins["bosses"].sort(key=lambda b: -b["kills"])
        ins["bossKills"] = sum(b["kills"] for b in ins["bosses"])
    gathering = []
    for g in gathers.values():
        g["items"] = sorted(g["items"].values(), key=lambda d: (-(d["q"] or 0), -d["times"]))
        if "from" in g:
            g["from"] = [{**f, "got": [{"id": i, "q": items[i]["q"], "count": n} for i, n in f["got"].items()]}
                         for f in sorted(g["from"].values(), key=lambda f: (f["id"] == 0, -f["times"], f["id"]))]
        gathering.append(g)
    crafting = [dict(c, by=sorted(c["by"])) for c in crafts.values()]
    return {"updated": int(time.time()), "totals": totals, "uploaders": len(players),
            "recent": recent_drops(evs, items, mobs, links),
            "mobs": sorted(mobs.values(), key=lambda m: (-m["seen"], -m["kills"])),
            "items": sorted(items.values(), key=lambda i: (-(i["q"] or 0), -i["times"])),
            # A zone where only gathering happened has nothing for this list: it's under Gathering
            "zones": sorted((z for z in zones.values() if not z["instance"] and (z["corpses"] or z["items"])),
                            key=lambda z: -z["corpses"]),
            "instances": sorted(instances.values(), key=lambda i: (-i["runs"], -i["corpses"])),
            "bosses": sorted(bosses.values(), key=lambda b: -b["kills"]),
            "gathering": sorted(gathering, key=lambda g: (g["skill"], -g["times"])),
            "crafting": sorted(crafting, key=lambda c: -c["count"]),
            "players": sorted(players.values(), key=lambda p: -p["corpses"])}


def main():
    if not os.path.isdir(DATA):  # a wrong argument (--help) would otherwise empty the live page
        sys.exit(f"nothing written: no data folder {DATA}. Usage: build_site.py [data dir] [output file]")
    info = {}
    QUALITY.update(item_quality.load(os.path.join(DATA, "quality.json")))
    result = build(sorted(events(info).values(), key=lambda e: e["t"]), info)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)
    print(f"wrote {OUT}: {result['totals']['kills']} kills, {len(result['mobs'])} mobs, {len(result['items'])} items")


if __name__ == "__main__":
    main()
