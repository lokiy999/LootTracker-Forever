#!/usr/bin/env python3
"""Brings catalog.json in line with the game, from the Tradebook addon (tradebook.cc, MIT). Run on the PC with the game:
  python3 craft/import_tradebook.py <Tradebook.lua> <Interface/AddOns/Tradebook/Data> <item cache.json>

Tradebook.lua is the addon's save file (WTF/Account/<account>/SavedVariables): opening a profession's window once in
game saves every recipe the game lists for it, learned or not, with its reagents. Only that recipe list is read here;
characters are the uploads' business (tradebook.py). The addon's Data folder has skill levels from the game's tables
and where each recipe is learned. Run it after import_wowhead.py, which knows nothing of the extra professions:
  - reagents and amounts made: the game's, for every recipe it lists (Blizzard changes them)
  - recipes catalog.json doesn't have (Cooking, First Aid, Fishing) are added, with skill levels and trainer prices
  - recipes that aren't in Forever (Season of Discovery's own categories, Tradebook's `x`) are left out
  - "where": trainers, vendors, drops and quests; vendors only the Alliance can use are left out when there's another
  - "vendor": reagents a vendor sells without a limit for gold, price each (seen by players in game)
New items' names and quality come from Wowhead Forever's tooltips, kept in the cache file between runs.
"""
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "server"))
from import_wowhead import write_catalog  # noqa: E402
from luadata import Parser, as_list  # noqa: E402

PROFESSIONS = {197: "Tailoring", 333: "Enchanting", 171: "Alchemy", 185: "Cooking", 129: "First Aid", 356: "Fishing"}
STANDING = {4: "Friendly", 5: "Honored", 6: "Revered", 7: "Exalted"}
TOOLTIP = "https://nether.wowhead.com/forever/tooltip/item/{}"
MAX_NAMES = 4


def by_id(table):
    """luadata gives a table's keys as strings (or a list for 1..n): back to numbers"""
    if isinstance(table, list):
        return dict(enumerate(table, 1))
    return {int(k): v for k, v in (table or {}).items() if str(k).isdigit()}


def data_table(folder, file, name):
    """One `ns.<name> = { ... }` table of an addon data file, read as data."""
    text = open(os.path.join(folder, file), encoding="utf-8").read()
    m = re.search(rf"^ns\.{name} = (\{{.*?^\}})", text, re.M | re.S)
    if not m:
        raise SystemExit(f"{file}: no ns.{name} (a Tradebook update changed it?)")
    return by_id(Parser(f"v = {m[1]}").parse_file()["v"])


def item_info(i):
    """[name, quality] from Wowhead, or None when it has no page for the item"""
    req = urllib.request.Request(TOOLTIP.format(i), headers={"User-Agent": "forever-collection"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    return [d["name"], d.get("quality")]


def main(save, folder, cache_path):
    db = Parser(open(save, encoding="utf-8").read()).parse_file().get("TradebookDB")
    if not isinstance(db, dict) or not isinstance(db.get("recipes"), dict):
        raise SystemExit("not a Tradebook.lua with recipes in it")
    game = by_id(db["recipes"])
    target = os.path.join(HERE, "catalog.json")
    cat = json.load(open(target, encoding="utf-8"))
    cache = json.load(open(cache_path, encoding="utf-8")) if os.path.exists(cache_path) else {}

    levels = data_table(folder, "SkillLevels.lua", "RecipeLevels")
    vendors = data_table(folder, "RecipeVendors.lua", "RecipeVendors")
    drops = data_table(folder, "RecipeVendors.lua", "RecipeDrops")
    npcs = {**data_table(folder, "SourceData.lua", "SourceNames"), **data_table(folder, "RecipeVendors.lua", "RecipeVendorNames")}
    npc_zone = data_table(folder, "RecipeVendors.lua", "RecipeNpcZones")
    quests = data_table(folder, "RecipeVendors.lua", "RecipeQuestNames")
    factions = data_table(folder, "RecipeVendors.lua", "RecipeFactionNames")
    classic = data_table(folder, "SourceData.lua", "SourceData")
    required = data_table(folder, "SourceData.lua", "RecipeRequired")
    sides = data_table(folder, "NpcFactions.lua", "NpcFactions")
    shops = data_table(folder, "CommunityVendors.lua", "CommunityVendors")
    trainers = data_table(folder, "CommunityTrainers.lua", "CommunityTrainers")
    each = data_table(folder, "VendorPrices.lua", "VendorPrices")
    stacks = data_table(folder, "VendorStacks.lua", "VendorStacks")
    sells = data_table(folder, "SellPrices.lua", "SellPrice")
    zones = {int(a): n.strip() for a, n in re.findall(r"^\[(\d+)\]=\d+, -- (.+)$",
             open(os.path.join(folder, "Zones.lua"), encoding="utf-8").read(), re.M)}

    taught = {}  # (skill line, recipe name) -> (skill needed, price): what trainers' windows showed players
    for t in trainers.values():
        for s in as_list(t.get("services")):
            f = str(s).split("|")
            m = re.search(r"(\d+)$", f[4]) if len(f) > 5 else None
            if m and not f[1] and f[5].isdigit():
                k = (t.get("skill"), f[0])
                taught[k] = (int(m[1]), max(int(f[5]), taught.get(k, (0, 0))[1]))

    def people(ids, limit=MAX_NAMES):
        ids = [i for i in as_list(ids) if i in npcs]
        usable = [i for i in ids if (sides.get(i) or {}).get("o") != "A"]
        note = "" if usable or not ids else " (Alliance)"
        ids = usable or ids
        out = [{"npc": i, "name": npcs[i] + note, "zone": zones.get(npc_zone.get(i))} for i in ids[:limit]]
        return out, max(0, len(ids) - limit)

    def where(spell, r):
        """[{kind, names: [{npc|quest, name, zone}], more, note}], the ways to learn it Tradebook's data knows"""
        out, v, c = [], vendors.get(spell) or {}, classic.get(spell) or {}
        def add(kind, names=(), more=0, note=None):
            row = {"kind": kind, "names": list(names)}
            if more:
                row["more"] = more
            if note:
                row["note"] = note
            out.append(row)
        if c.get("a") == 1 or v.get("a") == 1:
            add("Starter")
        if (r["s"], r["n"]) in taught or v.get("tr") or c.get("t"):
            add("Trainer", note=None if (r["s"], r["n"]) in taught or v.get("tr") == 1 else "not confirmed in Forever")
        sold, more = people(v.get("v") or v.get("u") or (c.get("v") if not v else None))
        if sold:
            notes = [] if v.get("v") else ["not confirmed in Forever"]
            if v.get("fv"):
                notes.append(f"{v['fv']} Merchant's Favor")
            if v.get("cr"):
                notes.append(f"{STANDING.get(v['cr'], v['cr'])} with Durotar Supply and Logistics")
            rf = as_list(v.get("rf"))
            if len(rf) == 2:
                notes.append(f"{STANDING.get(rf[1], rf[1])} with {factions.get(rf[0], 'a faction')}")
            add("Vendor", sold, more, ", ".join(notes))
        d = drops.get(spell) or {}
        if d.get("w"):
            w = as_list(d["w"])
            add("Drop", note=f"world drop, level {w[0]}-{w[1]}")
        elif d.get("n"):
            names, more = [], 0
            for n in as_list(d["n"])[:MAX_NAMES]:
                n = as_list(n)
                if n[0] in npcs:
                    names.append({"npc": n[0], "name": npcs[n[0]], "zone": zones.get(npc_zone.get(n[0])), **({"chance": n[1] / 100} if n[1] else {})})
            add("Drop", names, max(0, len(as_list(d["n"])) - MAX_NAMES))
        elif v.get("d") or (c.get("d") and not v):
            names, more = people(v.get("d") or c.get("d"))
            total = c.get("dn") if not v.get("d") else None
            add("Drop", names, max(more, (total or 0) - len(names)), None if v.get("d") else "not confirmed in Forever")
        for q in as_list(v.get("q") or (c.get("q") if not v else None)):
            add("Quest", [{"quest": q, "name": quests.get(q) or f"quest {q}", "zone": None}])
        return out

    absent = {i for i, r in game.items() if r.get("x") or (vendors.get(i) or {}).get("x") == 4}
    known = {s for c in db.get("characters", {}).values() for p in c.get("professions", {}).values() for s in by_id(p.get("recipes"))}
    absent -= known
    have = {r["spell"]: r for r in cat["recipes"]}
    changed, added = [], []
    for spell, r in game.items():
        if spell in absent or not r.get("r") or r.get("s") not in PROFESSIONS:
            continue
        flat = as_list(r["r"])
        mats = {str(flat[n]): flat[n + 1] for n in range(0, len(flat), 2)}
        lv = as_list(levels.get(spell)) or [None] * 4
        row = have.get(spell)
        places = where(spell, r)
        if row is None:
            skill, price = taught.get((r["s"], r["n"]), (None, None))
            row = have[spell] = {
                "spell": spell, "name": r["n"], "profession": PROFESSIONS[r["s"]], "item": r.get("o") or None,
                "makes": max(1, round((r.get("q1", 1) + r.get("q2", 1)) / 2)) if r.get("o") else 0, "reagents": mats,
                "learn": skill or (vendors.get(spell) or {}).get("k") or (as_list(required.get(spell)) or [0])[0],
                "yellow": lv[1], "green": lv[2], "grey": lv[3],
                "source": list(dict.fromkeys(p["kind"] for p in places)), "trainer": price, "cooldown": None}
            added.append(row)
        elif row["reagents"] != mats:
            changed.append((row["name"], row["reagents"], mats))
            row["reagents"] = mats
        row["where"] = places
    gone = [have.pop(s) for s in sorted(absent) if s in have]
    recipes = sorted(have.values(), key=lambda r: (r["profession"], r["learn"], r["name"], r["spell"]))

    used = {r["item"] for r in recipes if r["item"]} | {int(i) for r in recipes for i in r["reagents"]}
    todo = sorted(i for i in used if str(i) not in cat["items"] and str(i) not in cache)
    with ThreadPoolExecutor(4) as pool:
        for i, info in zip(todo, pool.map(item_info, todo)):
            cache[str(i)] = info
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)
    made = {r["item"]: r["name"] for r in recipes}
    items = {}
    for i in sorted(used):
        info = cache.get(str(i)) or [made.get(i, f"item {i}"), None]
        items[str(i)] = cat["items"].get(str(i)) or [*info, None, sells.get(i)]
    print("no Wowhead page:", [(i, items[str(i)][0]) for i in sorted(used) if str(i) in cache and not cache[str(i)]])
    reagents = {int(i) for r in recipes for i in r["reagents"]}
    vendor = {}
    for n, shop in shops.items():
        if (sides.get(n) or {}).get("o") == "A":
            continue
        for i, s in by_id(shop.get("items")).items():
            if i not in reagents or i not in each or s.get("s") != -1 or s.get("c"):
                continue
            # the game's price each, only when the window agrees (reputation takes up to 20% off): a few vendors sell
            # herbs and crystals at many times that price (Mister Graphed, 5g for a Frilled Lichen)
            if any(0.75 <= s["p"] / n / each[i] <= 1.05 for n in {1, s.get("q", 1), stacks.get(i, 1)}):
                vendor[str(i)] = each[i]
    write_catalog({"fetched": cat["fetched"], "source": cat["source"], "game": datetime.date.fromtimestamp(os.path.getmtime(save)).isoformat(),
                   "items": items, "vendor": dict(sorted(vendor.items(), key=lambda x: int(x[0]))), "recipes": recipes}, target)
    print(f"reagents changed: {len(changed)}")
    for name, old, new in changed[:5]:
        print("  ", name, old, "->", new)
    print(f"added: {len(added)}; left out, not in Forever: {[r['name'] for r in gone]}")
    print(f"vendor prices: {len(vendor)}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
