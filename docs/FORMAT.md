# Save file format (version 1)

What `LootTrackerForever.lua` (WTF\Account\<account>\SavedVariables) holds. `server/validate.py` accepts exactly this;
anything else is refused, V+ `LootTrackerDB` files included. **Draft:** the addon's real save files fit it, but boss
fights aren't tested yet (TODO 4.7). A Wowhead Looter upload is converted to this too (`WOWHEAD.md`).

```lua
LootTrackerForeverDB = {
  format = 1,               -- this document
  game = "forever",         -- refused if not exactly this
  realm = "Realm", player = "Name", faction = "Alliance", class = "MAGE",
  guid = "Player-6949-00A39D60", -- the character that last saved: name + realm may not be unique on Forever
  chars = { ["Player-6949-00A39D60"] = { player = "Name", realm = "Realm", faction = "Alliance", class = "MAGE" } },
  addon = "0.6.1", interface = 16001,
  seq = 12,                 -- last event number used
  session = 3,              -- logins so far
  settings = { ... },       -- window position, hidden; not read by the site (0.7.0 / 0.7.1 also kept `log` and
                            -- `logHistory` for combat log switching, removed in 0.7.2, which clears them)
  stats = { ... },          -- the current character's window totals, worked out from its events; not read by the site
  events = { ... },         -- oldest first
  collection = { ... },     -- 0.6.0: per character, what it has learned and wears (below)
}
```

The file belongs to the account, not a character: every character on the account writes to the same `events`, and each
event's `id` says whose it is. `chars` names each one the first time it logs in with version 0.3.0 or later; until
then, older events stay credited to the character's ID.

Every event has `id` (`<guid>:seq`, unique, so an event in two uploads counts once), `t` (server time), `type`, `zone`
(name), `map` (uiMapID), and inside an instance `inst` (instance name), `instId`, `diff` (difficulty name).

| type | fields | meaning |
|---|---|---|
| `kill` (dungeon) | `hidden` = 1, `grp`; no `npc`, `g` or `by` | PARTY_KILL inside an instance, where the game makes both GUIDs secret |
| `kill` | `npc`, `g`, `name`, `by` (`me` / `party` / `pet`), `tap` (1 ours, 0 someone else's, missing if never seen alive), `xp` (1 paid XP), `grp` (group size, if grouped), `left` (1 corpse had loot for you) | PARTY_KILL |
| `loot` | `src` (`mob` / `object` / `other`), `npc` or `obj` (ID), `g`, `name` (if known), `how` (`gather`: skinning, mining, herbs, pick pocketing, fishing, disenchanting), `skill` (0.5.0: the gather spell ID, 8613 skinning, 2575 mining, 2366 herbs, 921 pick pocketing, 7620 fishing, 13262 disenchanting), `from` (0.5.0, disenchanting: the item disenchanted), `items` = list of `{id, count, q}`, `copper` | one corpse or object opened; each is counted once per session by its GUID |
| `made` | `item`, `count`, `spell` (the recipe cast just before, if within 3 seconds) | 0.5.0: a "You create:" line, i.e. crafting (conjured food and water too) |
| `boss` | `encounter`, `name`, `size`, `difficulty` (ID), `ok` (1 = killed, 0 = wipe), `secs` | ENCOUNTER_END |
| `got` | `item`, `count`, `who` | a loot chat line: what someone received, the only record of group and master loot handouts |
| `won` | `item`, `who` | a roll won |
| `login` | `session` | each login, for reading the log |

`g` is the last part of the mob's GUID. `q` is item quality (0-5). Item names are not stored: the site gets them from
Wowhead by ID. `copper` is the source's full amount, before any group split.

Converted Wowhead files add `via = "wowhead"` and `converted` (what was skipped) at the top, and `char` on each event.

## Collection snapshot (0.6.0)

`collection` is keyed by character ID, like `chars`, and each character's entry is replaced part by part whenever the
addon reads it again. It's for forever.lokiy.dev/collection/: TSM's file has no worn gear, and on Forever mounts and
companions are learned for the whole account (the item is used up), so neither is in TSM's bags.

```lua
collection = { ["Player-6949-00A39D60"] = {
  t = 1795361617,           -- last time any part was read
  mounts = { { id = 6, spell = 458, name = "Brown Horse" } },             -- learned: C_MountJournal (id = mount ID)
  pets = { { species = 40, npc = 7385, name = "Cat", n = 2 } },           -- owned, one row per kind: C_PetJournal
  worn = { { slot = 1, id = 16900, q = 4 } },                             -- equipped: inventory slot 1-19, item, quality
  recipes = { ["First Aid"] = { skill = 80, max = 150, t = 1795361617,
    known = { 3275 },                                                     -- recipe spell IDs (the crafting page's known recipes)
    unknown = { { id = 3276, name = "Heavy Linen Bandage" } } } },        -- not learned yet
  transmog = { { cat = 1, name = "Head", have = 12, total = 300 } },      -- 0.6.1: appearances per category
} }
```

| part | read | when |
|---|---|---|
| `mounts` | `C_MountJournal` (collected mounts); without it `GetCompanionInfo("MOUNT")`, which gives `npc` + `spell` instead of `id` | 5 s after login, NEW_MOUNT_ADDED, COMPANION_LEARNED |
| `pets` | `C_PetJournal` (owned pets; its filter and search decide what it lists); without it `GetCompanionInfo("CRITTER")`: `npc` + `spell` | 5 s after login, NEW_PET_ADDED, COMPANION_LEARNED |
| `worn` | `GetInventoryItemID` / `GetInventoryItemQuality` | 5 s after login, PLAYER_EQUIPMENT_CHANGED |
| `transmog` | 0.6.1: `C_TransmogCollection.GetCategoryCollectedCount` / `GetCategoryTotal` / `GetCategoryInfo` for categories 1-40 (Enum.TransmogCollectionType; one with no appearances is skipped). The counts are the account's, and the wardrobe's own filters may change them | 5 s after login, TRANSMOG_COLLECTION_UPDATED (5 s later) |
| `recipes` | the open profession window: `C_TradeSkillUI` (known and unknown); without it the old trade skill calls (known only, no `unknown`) | TRADE_SKILL_SHOW, TRADE_SKILL_LIST_UPDATE |

A part the game has no call for is left out (not an empty list), and so is `unknown` when only known recipes can be
read. Each profession keeps its last scan until its window is opened again; another player's linked recipe list is
ignored. Events Forever doesn't have are skipped. A name that is a secret value is left out.

## Looks (0.8.0)

`looks` is the account's transmog collection, for forever.lokiy.dev/transmog/. Once per file, not per character: every
character reads the same collected looks (checked in game 2026-12-30: 1,625 on a Priest and a Paladin).

```lua
looks = {
  t = 1798650000, n = 1625,          -- last time `owned` was written; how many IDs it has
  owned = { "a 1 z ...", "..." },    -- collected look sources (the game's ItemModifiedAppearance IDs: one per item)
  build = "71619",                   -- the game build `list` was read from
  list = { { cat = 1, ids = { "5 1 ..." } } },  -- the game's own list: look IDs (ItemAppearance) per category
}
```

- **ID lists** are text, about 12 KB for everything: the IDs sorted, each written as the step from the one before, in
  base 36, cut into strings of at most 190 characters. `"a 1 z"` = 10, 11, 46. The next string goes on counting from
  the last one. `server/looks.py` reads them.
- **owned**: `C_TransmogCollection.PlayerHasTransmogItemModifiedAppearance` for every ID up to 400,000, 4,000 at a time,
  never in combat. 10 s after login, and after TRANSMOG_COLLECTION_UPDATED at most every 5 minutes. A look learned or
  lost in between is saved within seconds (TRANSMOG_COLLECTION_SOURCE_ADDED / _REMOVED). A scan that isn't finished, or
  finds nothing, saves nothing.
- **list** (0.8.1): `GetCategoryAppearances(category)`, without the slot being dressed: with none the game lists the whole
  category. It leaves out what the character's class can't use (4,196 looks on the Priest, 4,463 on
  the Paladin), so the lists of all characters are added up. A new game build starts it again.
- Categories are those of the snapshot's `transmog`: 1 Head to 27 Crossbows (Enum.TransmogCollectionType).

## How the site counts a kill

- Every looted corpse without `how`, once per `npc` + `g`, even if two players looted it or a reload lost the session's memory.
- A `kill` nobody looted, only if it was played alone (`by` isn't `party`, no `grp`), nothing was left on it (no `left`),
  and it was ours: `tap = 1`, or no `tap = 0` and `xp = 1`.

Why: `FINDINGS.md`. Group kills without loot don't count because someone else may have looted them. Hidden dungeon kills
never count for a mob, only in the uploader's own total.

Those are the drop-rate basis (a mob's `kills`, "Looted" on the site). Its Kills column (`seen`, since 2026-11-22) is
every kill or looted corpse once, plus combat log deaths the addon has no record of (below).

## Combat log uploads (2026-11-29)

**Not taken any more since 2027-01-02** (Lokiy): the upload page refuses them. The approved ones still count, and the reader
(`site/upload/combatlog.js`), its checks and `match_deaths` stay. What follows is how they work.

The upload page reads a `WoWCombatLog-*.txt` in the browser (`site/upload/combatlog.js`) and sends this instead of it:

```lua
LootTrackerForeverDB = {
  format = 1, game = "forever", via = "combatlog", realm = "", -- filled from the GUID by the server
  player = "Lokiy", guid = "Player-6949-00A39D60",           -- the log's first source flagged as "mine" and a player
  addon = "combatlog-1.60.1",                                 -- the log's BUILD_VERSION: Forever is 1.60 and up
  events = {
    { id = "log:Creature-0-7083-2970-47697-263055-00100B4A00", type = "death", t = 1795902266, npc = 263055,
      name = "Crab", zone = "The Drowned City", inst = "The Drowned City", instId = 2970 },
  },
}
```

- One `death` per creature that had both `UNIT_DIED` and `PARTY_KILL` (died to the player or their group); none in
  battlegrounds. Nothing else: no other players' names, no damage, no loot.
- `id` is the mob's real GUID from the log, so the same death in two players' logs, or one log sent twice, is one
  event. Addons only get a scrambled GUID (`g`), so a death can't be matched to the addon's records by GUID.
- `t`: the log's local time, turned into Unix time by the browser (the PC's time zone).
- `zone` / `inst` / `instId` from the last `ZONE_CHANGE,<instance ID>,"<name>",<difficulty>`; difficulty 0 is the open
  world. The site uses the addon's name for an instance ID (the log also names sub-zones like "Atal'Byzal").
- The site (`build_site.py` `match_deaths`): a death the addon already has (its kill of the same NPC within 10 s, or a
  looted corpse without a kill event up to 300 s later) is counted once; the rest add to the mob's and the instance's
  kills, never to the drop-rate basis or a player's kill count.

## Notes

- `got` and `won` lines are skipped when the chat text is secret (possibly during encounters; TODO 3.2 tests this), and
  the file's `skipped` count says how many were.
- A failed read in a fight loses that one record, adds to `errors` and keeps `lastError`.
