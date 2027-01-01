"""Boss items handed out before the uploader opened the corpse (Lokiy, 2027-01-01).

The addon reads a corpse's items from the loot window. In a group, a roll can be over before the uploader opens the
corpse, or they never open it: the item is then only in the loot chat ("Bob receives loot: [item]"). mark() finds those
chat lines and says which boss each came from. build_site.py and build_db.py both read its answer from the event:

    e["drop"] = {"npc": creature id, "g": the corpse's id (or the boss kill's event id when nobody opened it), "sure": bool}

Only green and better: a group rolls for those. Grey and white items go to whoever opens a corpse, skins or mines, so a
line about them says nothing about the boss. Of those, only a line with no loot window for its item, right after a boss
kill, is looked at. Then, on what opened corpses show:
  - the boss has held the item in an opened corpse: it's the boss's ("sure");
  - the item was never in any loot window: assumed to be the boss's (not "sure"); not a crafting material, which a group
    member can have skinned or disenchanted;
  - only others have held it: theirs when that is one unit killed in this run, otherwise nobody's;
  - two bosses fit equally well: nobody's.
Nobody's still counts for the dungeon (e["drop"] has no npc). Assumed drops are never proof for another one, and all of
it is worked out again on every build, so a later corpse corrects an assumption.

"inst" is there only when the drop belongs to another side of the dungeon than the line.

Some quest items give everybody in the group their own copy (Lokiy, 2027-01-01: one kill, one drop). The chat then has a
line per player. All but one get "copy": True, with the npc and g of the drop they are a copy of: who got one, but not
another drop. Any quality, also after the corpse was opened. mark()'s personal() says which items: a quest item a player can
only hold one of. Two of an item that go to two players are two drops.
"""
import bisect
import collections

from luadata import as_list

PAIR_BEFORE, PAIR_AFTER = 10, 180  # a line belongs to a window with its item this many seconds around it
SAME_LINE = 5      # one chat line seen by two uploaders (build_site.GOT_MATCH)
SAME_KILL = 30     # one boss kill seen by two uploaders
OPEN_AFTER = 600   # a boss corpse is opened within this many seconds of the kill
UNOPENED = 180     # a corpse nobody opened: its rolls are over by then
RUN_BACK = 7200    # "killed in this run", for an item only another unit drops
COPIES = 600       # everybody has taken their own copy of a quest item within this many seconds
LEARN_AFTER = 180  # an encounter named after nobody: its boss is the corpse opened this soon after, every time


def boss_kills(evs):
    """Boss kills, one per kill also when two uploaders were there: [{t, enc, name, inst, by: {uploaders}, id}]"""
    out = []
    for e in evs:
        if e["type"] != "boss" or e.get("ok") != 1:
            continue
        same = next((b for b in reversed(out[-10:]) if b["enc"] == e.get("encounter") and abs(e["t"] - b["t"]) <= SAME_KILL
                     and e["uploader"] not in b["by"]), None)
        if same:
            same["by"].add(e["uploader"])
        else:
            out.append({"t": e["t"], "enc": e.get("encounter"), "name": e.get("name"), "inst": e.get("inst"), "instId": e.get("instId"), "by": {e["uploader"]},
                        "id": e.get("id"), "npc": None, "opened": None})
    return out


def find_corpses(bosses, corpses, names):
    """The boss kills with their creature ID and, when it was opened, its corpse's loot event. A fight against two bosses
    gives one for each."""
    times = [c["t"] for c in corpses]
    named = collections.defaultdict(set)
    for npc, name in names.items():
        named[name].add(npc)
    total = collections.Counter(c["npc"] for c in corpses)

    def near(b, after):
        return [c for c in corpses[bisect.bisect_left(times, b["t"] - 2):bisect.bisect_right(times, b["t"] + after)] if c["uploader"] in b["by"]]

    out, by_enc = [], collections.defaultdict(list)
    for b in bosses:
        by_enc[b["enc"]].append(b)
    others = {npc for b in bosses for npc in named.get(b["name"], ())}
    for kills in by_enc.values():
        ids = named.get(kills[0]["name"], set()) & set(total)
        if not ids:  # "Balnazzar" is looted as Grand Crusader Dathrohan: learned, from two kills on
            found, opened = collections.Counter(), collections.Counter()
            for b in kills:
                cs = near(b, LEARN_AFTER)
                found.update({c["npc"] for c in cs})
                opened.update(c["npc"] for c in cs)
            ids = {n for n, k in found.items() if k >= 2 and 2 * k > len(kills) and opened[n] == total[n] == k} - others
            for b in kills:
                for n in ids or {None}:
                    out.append({**b, "npc": n, "opened": next((c for c in near(b, OPEN_AFTER) if c["npc"] == n), None)})
            continue
        for b in kills:  # several creatures can share the boss's name: the one looted
            own = next((c for c in near(b, OPEN_AFTER) if c["npc"] in ids), None)
            out.append({**b, "npc": own["npc"] if own else next(iter(ids)) if len(ids) == 1 else None, "opened": own})
    return sorted(out, key=lambda b: b["t"])


def lines_without_window(evs):
    """Loot chat lines whose item is in no loot window around them, each line once however many uploaders saw it. The
    same matching as build_db.py's collect(): a window's item answers for one line."""
    windows = collections.defaultdict(list)
    for e in evs:
        if e["type"] == "loot" and not e.get("wowhead"):  # Wowhead's addon keeps no chat lines
            for x in as_list(e.get("items")):
                windows[x["id"]].append([e["t"], False])
    seen, out = {}, []
    for e in evs:
        if e["type"] not in ("got", "won") or not e.get("item") or not e.get("who"):
            continue
        times = seen.setdefault((e["who"], e["item"], e.get("count") or 1), [])
        if any(abs(e["t"] - t) <= SAME_LINE for t in times):
            continue
        times.append(e["t"])
        near = [w for w in windows[e["item"]] if not w[1] and -PAIR_BEFORE <= e["t"] - w[0] <= PAIR_AFTER]
        if near:
            min(near, key=lambda w: abs(e["t"] - w[0]))[1] = True
        else:
            out.append(e)
    return out


def mark_copies(evs, lines, personal):
    """Marks the lines that are another player's copy of a quest item: of the loot window with the item nearest in time,
    or of the first line when no window had it. -> [(first line, its copies)], to place once the first line is."""
    windows, first = collections.defaultdict(list), {}
    for e in evs:
        if e["type"] == "loot" and not e.get("how"):
            for x in as_list(e.get("items")):
                if personal(x["id"]):
                    windows[e["uploader"], x["id"]].append(e)
    groups = []
    for e in lines:
        key = (e["uploader"], e["item"])
        if not personal(e["item"]):
            continue
        near = [w for w in windows[key] if abs(w["t"] - e["t"]) <= COPIES]
        if near:
            w = min(near, key=lambda w: abs(w["t"] - e["t"]))
            e["drop"] = {"npc": w.get("npc") if w.get("src") == "mob" else None, "g": w.get("g") or w.get("id"), "sure": True, "copy": True}
        elif key in first and e["t"] - first[key][0]["t"] <= COPIES:
            first[key][1].append(e)
            e["drop"] = {"npc": None, "g": first[key][0].get("id"), "sure": False, "copy": True}
        else:
            first[key] = (e, [])
            groups.append(first[key])
    return groups


def mark(evs, names, quality, material=lambda iid: False, chest=frozenset(), personal=lambda iid: False):
    """Writes e["drop"] on the lines it can place (see above). evs: sorted by time, no combat log deaths. names:
    {creature id: name}. quality: {item id: quality}; an item without one waits for its lookup. material(item id): is it
    a crafting material. chest: items only a chest gives: the dungeon's, never a boss's. personal(item id): does everybody
    in the group get their own copy.
    -> the boss kills, with their creature ID and whether their corpse was opened."""
    for e in evs:
        e.pop("drop", None)
    corpses = [e for e in evs if e["type"] == "loot" and e.get("src") == "mob" and e.get("npc") and not e.get("how")]
    held, seen = collections.defaultdict(set), set()
    for e in evs:
        if e["type"] == "loot":
            for x in as_list(e.get("items")):
                seen.add(x["id"])
                if e.get("src") == "mob" and e.get("npc") and not e.get("how"):
                    held[x["id"]].add(e["npc"])
    bosses = find_corpses(boss_kills(evs), corpses, names)
    times = [b["t"] for b in bosses]

    def drop(b, sure):
        return {"npc": b["npc"], "g": (b["opened"] or {}).get("g") or b["id"], "sure": sure}

    lines = lines_without_window(evs)
    groups = mark_copies(evs, lines, personal)
    for e in lines:
        t, iid = e["t"], e["item"]
        if e.get("drop") or not e.get("inst"):
            continue
        if iid in chest:
            e["drop"] = {"npc": None, "g": e.get("id"), "sure": True}
            continue
        if (quality.get(iid) or 0) < 2:
            continue
        before = [b for b in bosses[bisect.bisect_left(times, t - RUN_BACK):bisect.bisect_right(times, t + 2)]
                  if e["uploader"] in b["by"] and (b["inst"] == e["inst"] or personal(iid) and iid in held and b["npc"] in held[iid]
                                                   and b["instId"] and b["instId"] == e.get("instId"))]
        # what was still in an opened corpse is in its window: only until then can an item have left it unseen. Not so for
        # a quest item everybody gets a copy of: the window shows the uploader's own, and none if they have it already
        if personal(iid):
            fits = [b for b in before if t <= b["t"] + COPIES]
        else:
            fits = [b for b in before if t <= (b["opened"]["t"] + 2 if b["opened"] else b["t"] + UNOPENED)]
        if not fits:
            continue
        sure = [b for b in fits if b["npc"] in held[iid]]
        if len(sure) == 1:
            e["drop"] = drop(sure[0], True)
            if sure[0]["inst"] != e["inst"]:  # a copy taken when the group was already on the dungeon's other side; the
                e["drop"]["inst"] = sure[0]["inst"]  # line itself stays there, or it would start a run of its own
        elif not sure and iid not in seen and len(fits) == 1 and fits[0]["npc"] and not material(iid):
            e["drop"] = drop(fits[0], False)
        else:
            e["drop"] = {"npc": None, "g": e.get("id"), "sure": False}
            if not sure and len(held[iid]) == 1:
                unit = next(iter(held[iid]))
                killed = [b for b in before if b["npc"] == unit]
                corpse = next((c for c in corpses if c["npc"] == unit and c["uploader"] == e["uploader"] and c.get("g")
                               and -2 <= c["t"] - t <= OPEN_AFTER), None)
                if killed:
                    e["drop"] = drop(killed[-1], True)
                elif corpse:
                    e["drop"] = {"npc": unit, "g": corpse["g"], "sure": True}
    for e, copies in groups:
        for c in copies if e.get("drop") else ():
            c["drop"] = {**e["drop"], "copy": True}
    return bosses
