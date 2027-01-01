#!/usr/bin/env python3
"""The item database forever.lokiy.dev/db/: every item and unit seen in the approved uploads, for site/db/ and the item pages.

    python3 build_db.py [data dir] [web folder, /var/www/forever/db]

Reads the uploads through build_site.py (its events, runs, disenchant links and counts; nothing there is changed) and what
Wowhead says about each item from <data dir>/wowhead-details.json (wowhead_details.py, which looks up what this script
lists in <data dir>/db-wanted.json; run that, then this again). Writes <web folder>/data/:

    items.json       one row per item for the list and its filters (columns: "cols")
    item/<n>.json    n = item id % 64: {id: tooltip lines, sources, who got it, what became of it, latest records}
    units.json       one row per unit (mob) for the unit list (columns: "cols")
    unit/<n>.json    n = unit id % 64: {id: kills, where, every drop with its counts, what gathering gave, latest drops}
    places.json      {dungeon, raid or zone: runs, bosses, drops and units there}
    search.json      names for the search box on every page: units, places, bosses fought under another name, objects

They are built in a staging folder next to the data dir's files, then copied over with rsync: unchanged files stay as they
are and the live folder is complete at every moment. Nothing private goes in: no prices, sales or stock (TSM's).

What counts as one record of an item:
- a corpse, chest or other loot window it was in ("dropped"), or a gather that gave it;
- a loot chat line ("X receives loot") nobody's window explains: another group member opened that corpse, or the addon
  didn't see where it came from. A line within PAIR_BEFORE / PAIR_AFTER seconds of a window with the item is that drop.
  When handed_out.py (through build_site.build()) could tell which boss handed it out, it's a drop of that boss. Its
  "copy": everybody in the group got one of a single drop (quest items); only who got it is kept.
Crafting ("You create") is counted apart. "Who got it" comes from the chat lines.
"""
import collections
import glob
import hashlib
import json
import os
import pickle
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ARGS, sys.argv = sys.argv, sys.argv[:1]  # build_site.py reads its own paths from the command line
import build_site  # noqa: E402
import handed_out  # noqa: E402
import item_stats  # noqa: E402
from luadata import Parser, as_list  # noqa: E402
sys.argv = ARGS

PAIR_BEFORE, PAIR_AFTER = handed_out.PAIR_BEFORE, handed_out.PAIR_AFTER  # a group roll is decided up to a few minutes after the corpse was opened
FILES = 64
LATEST = 60  # records kept per item
PEOPLE = 40  # receivers listed per item
COLS = ["id", "name", "q", "type", "section", "lv", "il", "slot", "bind", "cls", "stats", "icon", "seen", "made", "first", "last",
        "places", "kinds", "top", "people", "mine", "de", "srcs"]
UNIT_COLS = ["id", "name", "lmin", "lmax", "type", "rank", "seen", "looted", "last", "places", "drops"]
KINDS = ["Mob", "Chest or object", "Other loot", "Group loot", "Skinning", "Mining", "Herbalism", "Pick Pocketing", "Fishing",
         "Disenchanting", "Herbalism or Mining", "Skinning or Pick Pocketing", "Crafted"]
MOB, OBJECT, OTHER, GROUP = KINDS[:4]
CRAFTED = "Crafted"


def cached_parser(folder):
    """A Parser that keeps each parsed upload in folder: uploads never change, and reading them takes most of the time."""
    os.makedirs(folder, mode=0o700, exist_ok=True)
    used = set()

    class Cached:
        def __init__(self, text):
            self.text = text

        def parse_file(self):
            path = os.path.join(folder, hashlib.sha256(self.text.encode()).hexdigest() + ".pickle")
            used.add(path)
            try:
                with open(path, "rb") as f:
                    return pickle.load(f)
            except (OSError, EOFError, pickle.UnpicklingError):
                db = Parser(self.text).parse_file()
            with open(path + ".tmp", "wb") as f:
                pickle.dump(db, f, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(path + ".tmp", path)
            return db

        @staticmethod
        def tidy():
            for p in glob.glob(os.path.join(folder, "*.pickle")):
                if p not in used:
                    os.remove(p)
    return Cached


def source_of(e):
    """(kind, id or place name) of a loot window"""
    if e.get("how"):
        skill, key, _ = build_site.gather_kind(e)
        return skill, key[1] if len(key) > 1 else None
    if e.get("src") == "mob" and e.get("npc"):
        return MOB, e["npc"]
    if e.get("src") == "object" and e.get("obj"):
        return OBJECT, e["obj"]
    return OTHER, None


def collect(evs, links):
    """{item id: {"recs": [...], "got": {who: [times, count]}, "mine": n, "made": n, ...}} and how often each source was looted"""
    ours = {e["uploader"].split("-")[0] for e in evs}
    items, opened, windows = {}, collections.Counter(), {}

    def item(iid):
        return items.setdefault(iid, {"recs": [], "got": {}, "mine": 0, "made": 0, "makes": 0, "makers": set(), "makeT": [],
                                      "de": 0, "deT": [], "gave": collections.Counter(), "quality": None})

    def got(iid, who, count):
        g = item(iid)["got"].setdefault(who, [0, 0])
        g[0] += 1
        g[1] += count
        if who in ours:
            item(iid)["mine"] += 1

    for e in evs:
        if e["type"] == "made":
            i = item(e["item"])
            i["made"] += e.get("count", 1)
            i["makes"] += 1
            i["makers"].add(e["uploader"].split("-")[0])
            i["makeT"].append(e["t"])
        if e["type"] != "loot":
            continue
        kind, sid = source_of(e)
        if kind != MOB:  # a mob's corpses are counted by build_site.py, once each
            opened[kind, sid] += 1
        if e.get("skill") == build_site.DISENCHANT and e.get("from"):
            item(e["from"])["de"] += 1
            item(e["from"])["deT"].append(e["t"])
            for x in as_list(e.get("items")):
                item(e["from"])["gave"][x["id"]] += x.get("count", 1)
        for x in as_list(e.get("items")):
            r = {"t": e["t"], "kind": kind, "sid": sid, "place": e.get("inst") or e.get("zone"), "inst": bool(e.get("inst")),
                 "n": x.get("count", 1), "who": None, "into": None, "at": e.get("g") or e["id"]}
            i = item(x["id"])
            i["recs"].append(r)
            i["quality"] = x["q"] if x.get("q") is not None else i["quality"]
            windows.setdefault(x["id"], []).append(r)
            if e["wowhead"]:  # Wowhead's addon keeps no chat lines: what the uploader looted, they got
                r["who"] = e["uploader"].split("-")[0]
                got(x["id"], r["who"], r["n"])
    lines = {}
    for e in evs:
        if e["type"] not in ("got", "won") or not e.get("item") or not e.get("who"):
            continue
        who, iid, n = e["who"], e["item"], e.get("count") or 1
        seen = lines.setdefault((who, iid, n), [])
        if any(abs(e["t"] - t) <= build_site.GOT_MATCH for t in seen):
            continue  # two uploaders in one group saw the same line, or a roll won and then received
        seen.append(e["t"])
        if (e.get("drop") or {}).get("copy"):
            got(iid, who, n)
            continue
        near = [r for r in windows.get(iid, ()) if r["who"] is None and -PAIR_BEFORE <= e["t"] - r["t"] <= PAIR_AFTER]
        if near:
            r = min(near, key=lambda r: abs(e["t"] - r["t"]))
        else:
            r = {"t": e["t"], "kind": GROUP, "sid": None, "place": e.get("inst") or e.get("zone"), "inst": bool(e.get("inst")), "n": n, "at": e["id"]}
            drop = e.get("drop") or {}
            if drop.get("npc"):
                r.update(kind=MOB, sid=drop["npc"], at=drop["g"], assumed=not drop["sure"])
            if drop.get("inst"):  # taken when the group was already on the dungeon's other side
                r.update(place=drop["inst"], inst=True)
            item(iid)["recs"].append(r)
        r["who"], r["into"] = who, build_site.de_of(links, e)
        got(iid, who, n)
    return items, opened


def unit_facts(lns):
    """What a unit's tooltip lines say: "Level 50 - 51 Humanoid (Elite)", or "Beast (Elite)" when Wowhead has no level yet"""
    m = re.match(r"(?:Level (?:(\d+)(?: - (\d+))?|\?\?)\s*)?(.*?)\s*(?:\((\w[\w ]*)\))?$", lns[0]) if lns else None
    if not m:
        return 0, 0, "", ""
    low, high, kind, rank = m.groups()
    return int(low or 0), int(high or low or 0), kind, "" if rank in (None, "Normal") else rank


def units(evs, site, items, names, wow):
    """(units.json, {unit id: details}): every mob killed, looted, skinned or pickpocketed. Call it after build_site.build():
    that names the dungeon parts in evs. Chances are times / looted, as on the item pages."""
    at, last, drops_at, latest = {}, {}, {}, {}
    for e in evs:
        drop = e.get("drop") or {}
        if drop.get("npc"):  # a boss nobody opened is known by what it handed out
            last[drop["npc"]] = max(last.get(drop["npc"], 0), e["t"])
            at.setdefault(drop["npc"], {}).setdefault((drop.get("inst") or e.get("inst") or e.get("zone"), bool(drop.get("inst") or e.get("inst"))), set()).add(drop["g"])
        npc = e.get("npc")
        if not npc or not (e["type"] in ("kill", "death") or (e["type"] == "loot" and e.get("src") == "mob")):
            continue
        last[npc] = max(last.get(npc, 0), e["t"])
        spot = (e.get("inst") or e.get("zone"), bool(e.get("inst")))
        if spot[0]:
            at.setdefault(npc, {}).setdefault(spot, set()).add(e.get("g") or e["id"])
    for iid, i in items.items():
        for r in i["recs"]:
            if r["kind"] == MOB:
                drops_at[r["sid"], iid] = max(drops_at.get((r["sid"], iid), 0), r["t"])
                latest.setdefault(r["sid"], []).append((r["t"], iid, r["who"], r["n"], r["place"], r["inst"], bool(r.get("assumed"))))
    quality = {i["id"]: i["q"] for i in site["items"]}
    wow_items = wow.get("item") or {}

    def item(d):  # [id, quality, times, count, icon]
        w = wow_items.get(str(d["id"])) or {}
        q = d["q"] if d["q"] is not None else quality.get(d["id"])
        return [d["id"], q if q is not None else w.get("q"), d["times"], d["count"], w.get("i")]

    gathered = {}
    for g in site["gathering"]:
        if g["source"]["kind"] == "npc":
            gathered.setdefault(g["source"]["id"], []).append([g["skill"], g["times"], [item(d) for d in g["items"]]])
    all_units = {m["id"]: m for m in site["mobs"]}
    for npc in gathered:
        all_units.setdefault(npc, {"id": npc, "name": None, "seen": 0, "kills": 0, "corpses": 0, "empty": 0, "copper": 0, "drops": []})
    shared = collections.Counter(names.get(npc) for npc in all_units)
    bosses = {b["name"]: b for b in site["bosses"]}
    rows, details, places = [], {}, {}
    for npc, m in sorted(all_units.items()):
        lns = ((wow.get("unit") or {}).get(str(npc)) or {}).get("l") or []
        low, high, kind, rank = unit_facts(lns)
        name = names.get(npc)
        spots = sorted(((p, inst, len(g)) for (p, inst), g in at.get(npc, {}).items()), key=lambda s: (-s[2], s[0]))
        drops = [item(d) + [drops_at.get((npc, d["id"]), 0), d.get("assumed", 0)] for d in m["drops"]]
        drops.sort(key=lambda d: (-(d[1] or 0), -d[2], d[0]))
        rows.append([npc, name, low, high, kind, rank, m["seen"], m["kills"], last.get(npc, 0),
                     [places.setdefault(p, len(places)) for p, _, _ in spots], [d[0] for d in drops]])
        b = bosses.get(name) if name and shared[name] == 1 else None
        details[npc] = {"name": name, "lv": [low, high], "type": kind, "rank": rank, "more": lns[1:], "seen": m["seen"], "looted": m["kills"],
                        "corpses": m["corpses"], "empty": m["empty"], "copper": m["copper"], "last": last.get(npc, 0), "places": spots, "drops": drops,
                        "gathered": gathered.get(npc, []), "recs": sorted(latest.get(npc, []), key=lambda r: (-r[0], r[1], r[2] or ""))[:LATEST],
                        "recsAll": len(latest.get(npc, [])),
                        "boss": {"kills": b["kills"], "wipes": b["wipes"], "best": b["bestSecs"]} if b else None}
    return {"updated": site["updated"], "cols": UNIT_COLS, "places": list(places), "units": rows}, details


def place_pages(evs, site, items, unit_details, wow):
    """{dungeon, raid or zone: {...}} for /db/place/. Dungeons have the loot page's numbers (its instances)."""
    sizes, out = {}, {}
    for e in evs:
        size = re.match(r"(\d+) Player", e.get("diff") or "")
        if size and e.get("inst"):
            sizes[e["inst"]] = max(sizes.get(e["inst"], 0), int(size[1]))
    icon = lambda i: ((wow.get("item") or {}).get(str(i)) or {}).get("i")  # noqa: E731
    by_name = {}
    for npc, u in unit_details.items():
        by_name.setdefault(u["name"], []).append(npc)
    for x in site["instances"]:
        if not (x["mobs"] or x["drops"] or x["bosses"]):
            continue
        here = {m["id"] for m in x["mobs"]}
        bosses = []
        for b in x["bosses"]:
            ids = [n for n in by_name.get(b["name"], []) if n in here] or by_name.get(b["name"], [])
            if not ids:  # "Kirtonos" is the unit Kirtonos the Herald, "Ras Frostwhisperer" Ras Frostwhisper
                low = (b["name"] or "").lower()
                ids = [n for n in here if len(low) > 5 and len(unit_details[n]["name"] or "") > 5
                       and (unit_details[n]["name"].lower().startswith(low) or low.startswith(unit_details[n]["name"].lower()))]
            bosses.append([b["name"], ids[0] if len(ids) == 1 else 0, b["kills"], b["wipes"], b["bestSecs"]])
        out[x["name"]] = {"kind": "Raid" if sizes.get(x["name"], 0) > 5 else "Dungeon", "runs": x["runs"], "secs": x["avgSecs"], "last": x["last"], "bosses": bosses,
                          "units": [[m["id"], m["kills"], m["corpses"]] for m in x["mobs"]],
                          "drops": [[d["id"], d["q"], d["times"], d["count"], icon(d["id"]), d["npc"] or 0] for d in x["drops"]]}
    zones = {}
    for iid, i in items.items():
        for r in i["recs"]:
            if r["place"] and not r["inst"] and r["kind"] in (MOB, OBJECT, OTHER, GROUP):
                d = zones.setdefault(r["place"], {}).setdefault(iid, [set(), 0, collections.Counter()])
                d[0].add(r["at"])
                d[1] += r["n"]
                if r["kind"] == MOB:
                    d[2][r["sid"]] += 1
    there = {}
    for npc, u in unit_details.items():
        for p, inst, n in u["places"]:
            if not inst:
                there.setdefault(p, []).append([npc, n, None])
    for p in set(zones) | set(there):
        if p in out:
            continue
        drops = [[iid, items[iid]["quality"] if items[iid]["quality"] is not None else build_site.QUALITY.get(iid), len(at), n, icon(iid), by.most_common(1)[0][0] if by else 0]
                 for iid, (at, n, by) in zones.get(p, {}).items()]
        out[p] = {"kind": "Zone", "bosses": [], "units": sorted(there.get(p, []), key=lambda u: (-u[1], u[0])),
                  "drops": sorted(drops, key=lambda d: (-(d[1] or 0), -d[2], d[0]))}
    return out


def search_index(places, unit_details, details):
    """What the search box finds besides items. A unit that is a boss somewhere says so; a boss fought under another name than
    its unit's (Balnazzar) is found on its own and opens its dungeon."""
    names = sorted(places)
    boss = {b[1] for p in places.values() for b in p["bosses"] if b[1]}
    at = {n: k for k, n in enumerate(names)}
    objects = {}
    for d in details.values():
        for s in d["src"]:
            if s.get("obj") and s.get("name"):
                objects[s["name"]] = objects.get(s["name"], 0) + s["times"]
    return {"places": [[n, places[n]["kind"]] for n in names],
            "units": [[i, u["name"], next((at[p[0]] for p in u["places"] if p[0] in at), -1), int(i in boss)] for i, u in unit_details.items() if u["name"]],
            "bosses": [[b[0], at[n]] for n in names for b in places[n]["bosses"] if not b[1] and b[0]],
            "objects": sorted(objects)}


def build(evs, info, wow):
    """(items.json, {item id: details}, units.json, {unit id: details}, ids to look up, places.json, search.json)"""
    site = build_site.build(evs, info)  # also gives every record its dungeon part's name (Stratholme's two sides)
    links = build_site.disenchant_links([e for e in evs if e["type"] != "death"])
    items, opened = collect(evs, links)
    kills = {m["id"]: m["kills"] for m in site["mobs"]}
    names = {m["id"]: m["name"] for m in site["mobs"] if m["name"]}
    names.update({int(k): v for k, v in wow.get("npc", {}).items() if v})
    names.update({int(k): v["n"] for k, v in wow.get("unit", {}).items() if v})
    objects = {int(k): v for k, v in wow.get("object", {}).items() if v}
    places, kinds, types, sections, sources = [], [], [k for k, _ in item_stats.TYPES], [], {}

    def index(lst, value):
        if value not in lst:
            lst.append(value)
        return lst.index(value)

    rows, details, wrong = [], {}, {}
    for iid, i in sorted(items.items()):
        w = (wow.get("item") or {}).get(str(iid)) or {}
        lns = item_stats.lines(w.get("h")) if w else []
        q = i["quality"] if i["quality"] is not None else w.get("q", build_site.QUALITY.get(iid))
        d = item_stats.details(w["n"], q, lns) if w else {"type": "unknown", "section": "Not looked up yet"}
        # The addon takes the bag item clicked just before a disenchant for the one that went in, which is sometimes wrong
        # (Linen Cloth): only gear of green quality and better can be disenchanted
        if i["de"] and ((w and "sl" not in d) or (q is not None and q < 2)):
            wrong[iid] = i["de"]
            i["de"], i["deT"], i["gave"] = 0, [], collections.Counter()
            for r in i["recs"]:
                r["into"] = None
        recs = sorted(i["recs"], key=lambda r: -r["t"])
        if not recs and not i["made"] and not i["de"]:
            continue  # only named by a disenchant that can't be right
        when = [r["t"] for r in recs] + i["makeT"] or i["deT"]
        # where it came from: one line per mob, object, skill and spot; group loot per place
        srcs = {}
        for r in recs:
            key = (r["kind"], r["sid"] if r["kind"] != GROUP else None, None if r["kind"] == MOB else r["place"])
            s = srcs.setdefault(key, {"k": r["kind"], "at": set(), "n": 0, "places": collections.Counter()})
            s["at"].add(r["at"])  # a boss can drop two of an item: one corpse, or its chance would pass 100%
            s["n"] += r["n"]
            s["places"][r["place"], r["inst"]] += 1
            if r["kind"] == MOB:
                s.update(npc=r["sid"], name=names.get(r["sid"]), of=max(kills.get(r["sid"], 0), 0))
            elif r["kind"] == OBJECT or (r["kind"] in ("Mining", "Herbalism", "Herbalism or Mining") and r["sid"]):
                s.update(obj=r["sid"], name=objects.get(r["sid"]))
            elif r["kind"] in ("Skinning", "Pick Pocketing", "Skinning or Pick Pocketing") and r["sid"]:
                s.update(npc=r["sid"], name=names.get(r["sid"]))
        out = []
        for (kind, sid, _), s in srcs.items():
            total = opened.get((kind, sid))
            if kind in (OBJECT, "Fishing", "Mining", "Herbalism", "Skinning", "Pick Pocketing", "Herbalism or Mining",
                        "Skinning or Pick Pocketing") and sid and total and sum(
                            1 for k in srcs if k[:2] == (kind, sid)) == 1:  # one place: how often the source was opened
                s["of"] = total
            s["times"] = len(s.pop("at"))
            s["places"] = [[p, inst, n] for (p, inst), n in s["places"].most_common(4)]
            out.append(s)
        out.sort(key=lambda s: (s["k"] == GROUP, -s["times"]))
        top = next((s for s in out if s["k"] != GROUP), out[0] if out else None)
        i_kinds = {s["k"] for s in out} | ({CRAFTED} if i["made"] else set())
        i_places = {r["place"] for r in recs if r["place"]}
        people = sorted(i["got"].items(), key=lambda kv: (-kv[1][0], kv[0]))
        rows.append([iid, w.get("n"), q, types.index(d["type"]), index(sections, d["section"]), d.get("lv", 0), d.get("il", 0), d.get("sl", ""),
                     d.get("b", ""), d.get("cl", item_stats.ALL_CLASSES), d.get("st", 0), w.get("i"), len(recs), i["made"],
                     min(when, default=0), max(when, default=0), sorted(index(places, p) for p in i_places),
                     sorted(index(kinds, k) for k in i_kinds),
                     [index(kinds, top["k"]), top.get("name") or (top["places"][0][0] if top["places"] else None), top["times"], top.get("of", 0),
                      top.get("npc", 0)] if top else 0,
                     len(people), i["mine"], i["de"], sorted({sources.setdefault(s["name"], len(sources)) for s in out if s.get("name")})])
        details[iid] = {"lines": lns, "seen": len(recs), "first": min(when, default=0), "last": max(when, default=0), "src": out,
                        "got": [[who, *n] for who, n in people[:PEOPLE]], "people": len(people), "mine": i["mine"], "de": i["de"],
                        "gave": sorted(i["gave"].items(), key=lambda kv: -kv[1]), "made": i["made"], "makes": i["makes"], "makers": sorted(i["makers"]),
                        "recs": [[r["t"], r["who"], r["kind"], r["sid"] if r["kind"] in (MOB, OBJECT) else None,
                                  (names if r["kind"] == MOB else objects).get(r["sid"]) if r["kind"] in (MOB, OBJECT) else None,
                                  r["place"], r["inst"], r["n"], r["into"], bool(r.get("assumed"))] for r in recs[:LATEST]]}
    index_json = {"updated": site["updated"], "uploaders": site["uploaders"], "cols": COLS, "types": item_stats.TYPES, "sections": sections,
                  "classes": item_stats.CLASSES, "stats": item_stats.STAT_LABELS, "places": places, "kinds": kinds, "srcs": list(sources), "items": rows}
    unit_json, unit_details = units(evs, site, items, names, wow)
    wanted = {"item": sorted(set(items) | {x for i in items.values() for x in i["gave"]}), "unit": sorted(unit_details),
              "object": sorted({s["obj"] for d in details.values() for s in d["src"] if s.get("obj")})}
    if wrong:
        print(f"disenchants left out, the item can't be disenchanted: {wrong}")
    places_json = place_pages(evs, site, items, unit_details, wow)
    return index_json, details, unit_json, unit_details, wanted, places_json, search_index(places_json, unit_details, details)


def write(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))


def publish(index_json, details, unit_json, unit_details, places_json, search_json, stage, live):
    """Everything into the staging folder, then only what changed over to the live one, each file moved in whole"""
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    write(os.path.join(stage, "places.json"), places_json)
    write(os.path.join(stage, "search.json"), search_json)
    for name, rows, each in (("item", index_json, details), ("unit", unit_json, unit_details)):
        os.makedirs(os.path.join(stage, name))
        write(os.path.join(stage, f"{name}s.json"), rows)
        for n in range(FILES):
            write(os.path.join(stage, name, f"{n}.json"), {i: d for i, d in each.items() if i % FILES == n})
    os.makedirs(live, exist_ok=True)
    # not -a: that sets a new time on unchanged files too, and browsers would fetch them again
    subprocess.run(["rsync", "-r", "--checksum", "--delay-updates", "--delete-after", stage + "/", live + "/"], check=True)


def main():
    data = ARGS[1] if len(ARGS) > 1 else "/home/lokiy/forever-data"
    web = ARGS[2] if len(ARGS) > 2 else "/var/www/forever/db"
    began = time.time()
    build_site.DATA = data
    build_site.Parser = cached_parser(os.path.join(data, "db-parsed"))
    build_site.QUALITY.update(build_site.item_quality.load(os.path.join(data, "quality.json")))
    try:
        with open(os.path.join(data, "wowhead-details.json"), encoding="utf-8") as f:
            wow = json.load(f)
    except FileNotFoundError:
        wow = {}
    info = {}
    evs = sorted(build_site.events(info).values(), key=lambda e: e["t"])
    build_site.Parser.tidy()
    index_json, details, unit_json, unit_details, wanted, places_json, search_json = build(evs, info, wow)
    write(os.path.join(data, "db-wanted.json.tmp"), wanted)
    os.replace(os.path.join(data, "db-wanted.json.tmp"), os.path.join(data, "db-wanted.json"))
    if not details:
        sys.exit("no items in the uploads: nothing published")
    publish(index_json, details, unit_json, unit_details, places_json, search_json, os.path.join(data, "db-stage"), os.path.join(web, "data"))
    left = sum(1 for kind, ids in wanted.items() for i in ids if str(i) not in (wow.get(kind) or {}))
    print(f"item database: {len(details)} items, {len(unit_details)} units, {left} lookups to do, {time.time() - began:.0f} s")


if __name__ == "__main__":
    main()
