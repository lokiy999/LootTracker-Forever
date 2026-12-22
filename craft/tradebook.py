"""Reads Tradebook.lua (WTF/Account/<account>/SavedVariables, the addon Tradebook, tradebook.cc) as data with
server/luadata.py; nothing is run. Taken per character: professions with their level and the recipes learned, and the
profession cooldowns running. Not taken: bags, bank, mail, prices shared by other players, settings.

  TradebookDB = { version = 5, characters = { ["<Name>-<Second name>"] = { name, second, class, faction, level,
      lastSeen = <unix time>,
      professions = { [<skill line>] = { name, rank, max, primary, scannedAt = <when its window was last read>,
                                         recipes = { [<spell>] = <difficulty> } } },
      cooldowns = { r<spell> = { id = <spell>, at = <unix time it is ready> } } } },
    recipes = { [<spell>] = { n = <name>, o = <item made>, s = <skill line>, ... } } }
Tradebook saves a recipe under a character only when the game says it is learned (Core/Scanner.lua), so the list is
exact as of the last time that profession's window was open. A save file in a newer form than this reader knows is
refused, never read as wrong recipes.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from luadata import Parser  # noqa: E402

VERSION = 5


class NotTradebook(ValueError):
    pass


def by_id(table):
    """luadata gives a table's keys as strings (or a list for 1..n): back to numbers"""
    if isinstance(table, list):
        return dict(enumerate(table, 1))
    return {int(k): v for k, v in table.items() if str(k).isdigit()} if isinstance(table, dict) else {}


def number(v):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def read(text):
    """-> [{"name": "Lokiy Volaurin" (as TSM writes it), "class", "faction", "saved", "professions": {name: {"level",
    "max", "secondary", "read", "recipes": [{"spell", "name", "item"}]}}, "cooldowns": [{"spell", "name", "ready"}]}]"""
    try:
        top = Parser(text).parse_file()
    except (ValueError, IndexError) as e:
        raise NotTradebook(f"Couldn't read the file as a SavedVariables file ({e}).")
    db = top.get("TradebookDB") if isinstance(top, dict) else None
    if not isinstance(db, dict):
        raise NotTradebook("This isn't Tradebook.lua (no TradebookDB in it).")
    if db.get("version") != VERSION:
        raise NotTradebook(f"Tradebook saved this file in another form (version {db.get('version')}; this reader knows "
                           f"{VERSION}). Nothing was taken: the reader needs an update.")
    info = by_id(db.get("recipes"))
    out = []
    for c in (db.get("characters") or {}).values() if isinstance(db.get("characters"), dict) else []:
        if not isinstance(c, dict) or not isinstance(c.get("name"), str) or not number(c.get("lastSeen")):
            continue
        profs = {}
        for p in by_id(c.get("professions")).values():
            if not isinstance(p, dict) or not isinstance(p.get("name"), str):
                continue
            rows = []
            for spell in sorted(by_id(p.get("recipes"))):
                r = info.get(spell) if isinstance(info.get(spell), dict) else {}
                rows.append({"spell": spell, "name": r.get("n") or "", "item": number(r.get("o"))})
            profs[p["name"]] = {"level": number(p.get("rank")), "max": number(p.get("max")), "secondary": not p.get("primary"),
                                "read": number(p.get("scannedAt")), "recipes": rows}
        cds = []
        for cd in (c.get("cooldowns") or {}).values() if isinstance(c.get("cooldowns"), dict) else []:
            if isinstance(cd, dict) and number(cd.get("id")) and number(cd.get("at")):
                r = info.get(cd["id"]) if isinstance(info.get(cd["id"]), dict) else {}
                cds.append({"spell": cd["id"], "name": r.get("n") or "", "ready": number(cd["at"])})
        second = c.get("second") if isinstance(c.get("second"), str) else ""
        out.append({"name": f"{c['name']} {second}".strip(), "class": c.get("class"), "faction": c.get("faction"),
                    "saved": number(c["lastSeen"]), "professions": profs, "cooldowns": cds})
    if not any(c["professions"] for c in out):
        raise NotTradebook("Tradebook's file has no professions yet: open each profession window once in game, log out, "
                           "then upload again.")
    return out
