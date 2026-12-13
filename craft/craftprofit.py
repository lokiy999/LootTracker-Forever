"""Reads CraftProfit.lua (WTF/Account/<account>/SavedVariables, the third-party addon CraftProfit by Vystery) as data
with server/luadata.py; nothing is run. Taken: auction prices, and which recipes each character has learned
(`learned`, by first name, for the page's "known by"). Not taken: the shopping list, settings, anything else.

CraftProfit writes its database in a packed form at logout (Core.lua PackDB / UnpackDB, CraftProfit 0.5.12):
  CraftProfitDB = { packed = 2, packedAt = <unix time>, realms = { ["Normal-Horde"] = {
      lastScan = <unix time of the last full AH scan>,
      prices = { "<id>.<buyout each>.<listed qty>.<minutes before packedAt>;..." },   -- lowest buyout
      mv     = { "<id>.<market value>.<units>.<minutes before packedAt>;..." },       -- depth value (cheapest 20%)
      ... history, ladders, purchases, daily (not used) } },
    learned = { ["<Name>-<realm or Unknown>"] = "<spell>,<spell>,..." } }   -- base 36 spell IDs
Numbers are base 36, entries separated by ";", a few hundred per string. One realm entry per Auction House (ruleset
and faction). Each item's price: its market value, unless that is more than a day older than its lowest buyout
(CraftProfit refreshes market values only in its slower depth scan), else the lowest buyout. The plain (unpacked) form, { prices = { [id] = { price, qty, time } }, mv = { [id] = { mv, units, time } } },
is read too. A CraftProfit update can change the format: anything this reader doesn't recognise is refused with a
message that says so, never read as wrong prices.
"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from luadata import Parser  # noqa: E402

PACK_VERSION = 2
ENTRY = re.compile(r"^([0-9a-z]+)\.([0-9a-z]+)\.([0-9a-z]+)\.([0-9a-z]+)$")
MAX_BAD = 0.02  # more entries than this that don't match the known form: the format changed, refuse the file
MAX_PRICE = 10 ** 11  # copper; anything above is not a price
MV_STALE = 86400  # a market value more than this older than the item's lowest buyout gives way to the buyout


class NotCraftProfit(ValueError):
    pass


def chunks(value):
    """The packed strings of one field: a list of strings (or one string)."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):  # luadata reads a Lua array as a dict 1..n or a list, depending on the file
        value = [value[k] for k in sorted(value) if isinstance(k, int)]
    if not isinstance(value, list):
        raise NotCraftProfit("CraftProfit's file has prices in a form this reader doesn't know (a CraftProfit update?).")
    return [s for s in value if isinstance(s, str)]


def unpack_field(value, base):
    """Packed id.a.b.minutes entries -> {id: (a, b, time)}. Raises when too many entries are unknown."""
    out, bad, total = {}, 0, 0
    for chunk in chunks(value):
        for entry in chunk.split(";"):
            if not entry:
                continue
            total += 1
            m = ENTRY.match(entry)
            if not m:
                bad += 1
                continue
            i, a, b, dt = (int(x, 36) for x in m.groups())
            out[i] = (a, b, base - dt * 60)
    if total and bad / total > MAX_BAD:
        raise NotCraftProfit(f"{bad} of {total} prices in CraftProfit's file aren't in the form this reader knows "
                             "(a CraftProfit update changed it?). Nothing was taken.")
    return out


def plain_field(value):
    """Unpacked { [id] = { a, b, time } } -> {id: (a, b, time)}."""
    out = {}
    if not isinstance(value, dict):
        return out
    for i, rec in value.items():
        if isinstance(rec, dict):
            rec = [rec[k] for k in sorted(rec) if isinstance(k, int)]
        if isinstance(i, int) and isinstance(rec, list) and len(rec) >= 3 and all(isinstance(x, (int, float)) for x in rec[:3]):
            out[i] = (int(rec[0]), int(rec[1]), int(rec[2]))
    return out


def read_learned(value):
    """learned = { [character] = "spell,spell,..." (base 36) } -> {character: [spell, ...]}. A form this reader doesn't
    know gives nothing (prices still count): only a list of known recipes is lost."""
    out = {}
    if not isinstance(value, dict):
        return out
    for name, spells in value.items():
        if not isinstance(name, str):
            continue
        if isinstance(spells, str):
            ids = [int(s, 36) for s in spells.split(",") if re.fullmatch(r"[0-9a-z]+", s)]
        elif isinstance(spells, dict):  # unpacked: { [spell] = true }
            ids = [s for s, v in spells.items() if isinstance(s, int) and v]
        else:
            continue
        out[name] = [s for s in ids if 0 < s < 10 ** 8]
    return out


def read(text):
    """-> {"market", "lastScan", "savedAt", "prices": {id: {"price", "kind" (mv|min), "qty", "time"}}, "other": [...],
    "learned": {character: [spell, ...]}}"""
    try:
        top = Parser(text).parse_file()
    except (ValueError, IndexError) as e:
        raise NotCraftProfit(f"Couldn't read the file as a SavedVariables file ({e}).")
    db = top.get("CraftProfitDB")
    if not isinstance(db, dict):
        if "TradeSkillMasterDB" in top:
            raise NotCraftProfit("This is TradeSkillMaster.lua: upload it in the TSM box above.")
        raise NotCraftProfit("This isn't CraftProfit.lua (no CraftProfitDB in it).")
    packed = db.get("packed")
    if packed is not None and packed != PACK_VERSION:
        raise NotCraftProfit(f"CraftProfit saved this file in a newer form (version {packed}; this reader knows "
                             f"{PACK_VERSION}). Nothing was taken: the reader needs an update.")
    realms = db.get("realms")
    if not isinstance(realms, dict) or not realms:
        raise NotCraftProfit("CraftProfit's file has no auction prices yet: run a CraftProfit Scan at the Auction House, "
                             "log out, then upload again.")
    base = db.get("packedAt") if packed else None
    if packed and not isinstance(base, int):
        raise NotCraftProfit("CraftProfit's file has no save time (packedAt): a form this reader doesn't know.")
    markets = {}
    for key, realm in realms.items():
        if not isinstance(realm, dict):
            continue
        if packed:
            mins, mvs = unpack_field(realm.get("prices", []), base), unpack_field(realm.get("mv", []), base)
        else:
            mins, mvs = plain_field(realm.get("prices")), plain_field(realm.get("mv"))
        prices = {}
        for i in set(mins) | set(mvs):
            mv_ok = i in mvs and 0 < mvs[i][0] <= MAX_PRICE
            min_ok = i in mins and 0 < mins[i][0] <= MAX_PRICE
            # market value where there is one, unless it is over a day older than the lowest buyout: CraftProfit only
            # refreshes it with its depth scan (Lokiy's file, 29 Nov: 381 of 503 were 2-4 days older than the buyout)
            if mv_ok and (not min_ok or mins[i][2] - mvs[i][2] <= MV_STALE):
                prices[i] = {"price": mvs[i][0], "kind": "mv", "qty": mvs[i][1], "time": mvs[i][2]}
            elif min_ok:  # else the lowest buyout
                prices[i] = {"price": mins[i][0], "kind": "min", "qty": mins[i][1], "time": mins[i][2]}
        last = realm.get("lastScan") if isinstance(realm.get("lastScan"), int) else 0
        markets[str(key)] = {"lastScan": last, "prices": prices}
    if not any(m["prices"] for m in markets.values()):
        raise NotCraftProfit("CraftProfit's file has no auction prices yet: run a CraftProfit Scan at the Auction House, "
                             "log out, then upload again.")
    # One Auction House per upload: the one scanned last (factions don't share one)
    market = max(markets, key=lambda k: (markets[k]["lastScan"], len(markets[k]["prices"])))
    return {"market": market, "lastScan": markets[market]["lastScan"], "savedAt": base,
            "prices": markets[market]["prices"], "other": sorted(k for k in markets if k != market),
            "learned": read_learned(db.get("learned"))}
