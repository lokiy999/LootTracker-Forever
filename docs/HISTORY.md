# History

Newest at the bottom. Every change gets an entry: what changed, why, and where.

## 2026-11-04: Plan and repo setup
- Research: WoW Forever uses the modern addon API with Midnight's restrictions (no combat log for addons); existing
  Forever loot addons are in-game only; the Wowhead Looter's file isn't a usable source. Summary at the top of
  `docs/TODO.md`.
- Plan written as `docs/TODO.md`, ordered top to bottom.
- Repo set up on the server at `/home/lokiy/forever` with deploy key `~/.ssh/github_forever` (host `github-forever`).
  Layout: `addon/`, `server/`, `site/`, `docs/`.

## 2026-11-04: Decisions and Caddy script
- Decisions 2.1-2.4 made. Address forever.lokiy.dev: DNS resolves; HTTPS waits for the Caddy block.
- `server/forever.caddy` + `server/caddy_add.sh`: adds the site with a backup, validates, reloads; the /admin password hash is read from the Caddyfile, not kept in this repo.

## 2026-11-04: First drafts of everything before in-game testing
- `addon/test/LootProbe/`: the test addon (3.1). `addon/LootTrackerForever/`: draft addon. `addon/test/harness.py` runs
  both on a fake WoW API in Lua 5.1: nothing has run in the real game yet.
- `docs/FORMAT.md`: save format 1. No kill events; the draft's rate basis is per corpse looted.
- `server/`: upload service, validate.py and preview.py copied from V+ without its cache uploads, port 8767, data in
  `~/forever-data`. New `build_site.py`, `cron.sh`, `test_flow.py` (end-to-end with made-up files).
- `site/`: new loot page, upload and admin pages from V+. Item and NPC links go to Wowhead's main address for now.
- Nothing is deployed: the service, cron job and pages aren't live.

## 2026-11-06: Real game data, kills, and Wowhead Looter uploads
- Read Lokiy's first session (LootProbe, Wowhead Looter and the combat log together): `docs/FINDINGS.md`. Addons can't
  read the combat log, but PARTY_KILL reaches them, so the site can count real kills. TODO 3.3-3.6 closed.
- `addon/LootTrackerForever/` 0.2.0: `kill` events (PARTY_KILL, with tag, XP, group and leftover loot), tags read from
  nameplates and the target while mobs are alive, copper read per corpse from the loot window instead of the purse,
  gathering marked so it isn't counted as drops, chat patterns fixed for Forever's wording, characters identified by GUID.
- `addon/test/LootProbe/` version 2: no combat log request (the likely cause of the "blocked" popup), no nameplate and
  health noise, a fresh log (version 1 was almost full), and tag and kill data for the dungeon test.
- `addon/test/replay.py`: replays a real LootProbe log through the addon. It found party kills labelled as pets, fixed.
  161 kills, 179 corpses and objects and 236 loot lines all match the log.
- `server/convert_wowhead.py` + `validate.py`: +Wowhead_Looter.lua can be uploaded (`docs/WOWHEAD.md`). On the same
  session 94 of its 95 mob corpses are identical to LootProbe's, and all 35 objects agree.
- `server/build_site.py`, `site/`: rates per kill; a corpse looted twice counts once; gathering stays out of the rates;
  links and tooltips use Wowhead's Forever pages, checked in a browser with real data.
- `server/cron.sh` installed in the crontab (Lokiy's yes, 2026-11-05) and fixed: tar failed if any file didn't exist yet.
- The addon stays private (Lokiy, 2026-11-05): password-protected zips at forever.lokiy.dev/admin/.
- The site and upload service still aren't live. The addon itself hasn't run in the game.

## 2026-11-06: One save file, several characters
- The addon's first real save file (435 kills, 422 loot records, no errors) held two characters and would have been
  refused: `validate.py` expected every event to belong to one. WoW keeps the file per account.
- `addon/LootTrackerForever/` 0.3.0: `chars` names every character, and the window's numbers are the current
  character's, worked out from its events at login. `/ltf reset confirm` says it clears every character.
- `server/validate.py`, `build_site.py`: each event is credited to the character in its id. Events from before 0.3.0 keep
  the character's ID until that character logs in once.

## 2026-11-07: Dungeon run; roll lines, hidden kills, LootProbe retired
- Read Lokiy's Ragefire Chasm run (`docs/FINDINGS.md`): bosses, loot windows and loot chat all work; kills arrive with
  secret GUIDs, and roll lines carry a loot history link in front.
- `addon/LootTrackerForever/` 0.4.0: roll lines are read (none were before: the link broke the pattern); a kill with
  secret GUIDs is saved as `kill` with `hidden = 1`.
- `server/validate.py`, `build_site.py`, `site/`: hidden kills count only in the uploader's own total (new Kills column
  on the player tab); dungeon rates are per looted corpse, and the page says so.
- LootProbe retired: removed from Lokiy's AddOns folder and from forever.lokiy.dev/admin/. Its last data is on the PC in
  `logs\forever-2026-11-07\`.

## 2026-11-07: forever.lokiy.dev is live
- Lokiy's yes: `site/index.html`, `site/upload/` and `site/admin/` copied to `/var/www/forever` (the "coming soon"
  page kept as `index.html.bak-2026-11-07`), and an empty `loot.json` built. No Caddy change was needed.
- Lokiy's upload code made (not auto-approved, as decided in 2.3); it's on the admin page.
- Deploying the pages again after a change: copy them from `site/` to `/var/www/forever` (same paths).

## 2026-11-07: Instances, gathering, crafting and characters on the site; addon 0.5.0
- `site/index.html`, `server/build_site.py`: new tabs Instances (runs, boss kills, looted corpses, gold; opening one
  shows its bosses, green-and-better drops and mobs), Gathering (per skill and source: node, skinned mob, the water
  fished, the item disenchanted, with rates per gather) and Crafting. "My loot" is now Characters: name in class colour,
  class, faction, and loot / gathered / crafted listed apart. Bosses moved into Instances; Zones are the open world.
  A run ends after an hour away from the instance; group members' overlapping runs are one run.
- `addon/LootTrackerForever/` 0.5.0: a gather says which skill (`skill`), a disenchant which item (`from`, from the bag
  item clicked before the cast: post-hooks only), and "You create:" lines are saved as `made` with the recipe.
- `server/validate.py` accepts those; `convert_wowhead.py` gives Wowhead's mining, herb and fishing loot their skill.
  Uploads from before 0.5.0 have no skill: the site guesses it from the source ("Herbalism or Mining").
- Tests: `addon/test/harness.py` (new gathering test), `server/test_flow.py` (instances, gathering, crafting, class).

## 2026-11-08: Addon 0.5.1, a corpse after a disenchant is a normal corpse
- First 0.5.0 play (Ruins of Lordaeron): disenchants named their item and crafting was saved, but a corpse opened
  within 5 seconds of a disenchant was saved as part of the disenchant (no corpse, its drop not counted for the mob),
  and twice, because the game fired LOOT_READY twice and gathered corpses aren't marked as seen.
- `addon/LootTrackerForever/` 0.5.1: disenchanting only tags loot from an item; one disenchant ends after its loot
  window. Harness test: a corpse a second after a disenchant, LOOT_READY twice, is one normal corpse.
- `server/build_site.py`: a 0.5.0 record of a mob tagged as a disenchant becomes a normal corpse, once per corpse, and
  is dropped if the corpse was also looted normally. `server/test_flow.py` checks it.

## 2026-11-12: A boss killed again starts a new run
- Ruins of Lordaeron on 2026-11-08: four quick runs (reset, last bosses again) within an hour counted as one run.
  `server/build_site.py` `count_runs`: a character's run also ends when a boss it already killed in that run dies
  again. `server/test_flow.py` checks it (Taragaman twice 10 minutes apart: a new run).

## 2026-11-12: Disenchanting is one row on the Gathering tab
- It was one row per item disenchanted (57 rows, mostly "1 time"). `server/build_site.py`: one Disenchanting row with
  everything it gave, plus `from`: each item disenchanted, how often and what it gave (id 0 = not recorded, before
  0.5.0). `site/index.html` shows both as sections when the row is opened. `server/test_flow.py` checks it.

## 2026-11-12: Admin actions only from the admin pages

Found in the website review of lokiy.dev (LootTracker HISTORY 31). The browser adds the /admin password to every
request for forever.lokiy.dev, also to a hidden form on another website, so another site could start an admin
action (for example: switch a code to auto-approve). `server/server.py` now refuses admin POSTs when the browser
says another site started them (`own_page()`: `Origin` must be forever.lokiy.dev or absent, `Sec-Fetch-Site`
same-origin or absent; `LOOT_UPLOAD_ORIGINS` overrides it). The public upload isn't affected. Tested on a test
port (own page passes, other site 403), service restarted. The other hole fixed on V+ (unchecked text in uploads)
doesn't exist here: `validate.py` already checks IDs and quality, and the page escapes names.

## 2026-11-12: Site: rows by keyboard, the 500-row limit says so, readable grey text

From the website review of lokiy.dev. `site/index.html`: rows that open can be reached with Tab and opened with
Enter or Space (`tabindex`, `aria-expanded`; focus returns to the row after the redraw); a list longer than 500
rows says "Showing the first 500 of N" instead of stopping silently; `--faint` is `#8792a0` (5.6:1, was 4.1:1).
`site/upload/index.html`: `--faint` `#948b83`, and the file field is hidden visually instead of `display: none`,
so Tab reaches it. Copied to `/var/www/forever` (backups `.bak-2026-11-12b`). Checked in the browser: Enter opens
a row and keeps the focus, a click closes it. Not changed: item names still come from Wowhead's script (by design,
FORMAT.md), so the Items tab filters by ID only.

## 2026-11-12: Fonts from our own server

Lokiy's answer to the website review: `site/index.html` and `site/upload/index.html` load Cinzel and Inter from
`site/fonts/` (`/fonts/fonts.css`, copied to `/var/www/forever/fonts/`) instead of Google Fonts, so no visitor's IP
goes to Google. Backups `.bak-2026-11-12c`.

## 2026-11-22: An empty realm comes from the character ID

Lokiy's new save file and Wowhead Looter file were both refused with "The file has no realm.": the game now gives
addons an empty realm name (`GetRealmName()` returns "", in both addons; the 11-17 upload still had it).
`server/convert_wowhead.py` `realm_of()`: an empty realm is taken from the realm number in the character ID
(`REALMS`: 6949 = "CAMWOW EU5 Realm 7 PvE", any other number "Realm <n>"), so characters keep the "Name-Realm" of
their earlier uploads and the site doesn't split them. Used by `validate.py` (the file's realm and `character()`,
which `build_site.py` shares) and by the Wowhead converter, where the ID comes from `wlProfileData` and the realm is
filled before event IDs are made (a Wowhead event sent again still counts once). `server/test_flow.py` checks it.
Both real files now pass: 2,439 corpses for Lokiy and Udolamin, 62 from Wowhead. The addon itself is unchanged.

## 2026-11-22: Battlegrounds left out of the site

Lokiy's 11-22 upload put Arathi Basin and Warsong Gulch on the Instances tab. Lokiy: a Battlegrounds tab only if
they have loot. They have none of ours: 459 kills (players, hidden), 11 small copper loots, 3 lines of someone else
disenchanting, and the Marks of Honor (20558, 20559), which arrive as "You create:" and so were on the Crafting tab
with whatever spell was cast last. `server/build_site.py` skips every event with `instId` in `BATTLEGROUNDS`
(30 Alterac Valley, 489 Warsong Gulch, 529 Arathi Basin); the uploads keep them. `server/test_flow.py` checks it.
Site rebuilt: 11 instances, the marks gone from Crafting, Lokiy's kill count without the battleground kills.

## 2026-11-22: Mobs tab shows every kill

Lokiy: "the mob kills seem low". The Kills column was the drop-rate basis (looted corpses + solo kills that left
nothing), so group kills nobody in the uploads looted were missing: 1,728 of about 3,300 open-world kills in the 11-22
upload (Cave Yeti 41 of 68), and mobs that never drop anything (Silithid Swarm) weren't listed. Lokiy chose to show
every kill and keep the rates as they were. `server/build_site.py`: each mob gets `seen` (every kill or looted corpse,
each `npc` + `g` once; hidden dungeon kills have no mob) and `totals.seen`; `kills` stays the basis. `site/index.html`:
Kills = `seen`, a new Looted column = the basis, the big Kills number = `totals.seen`, and the note says rates are per
looted kill. `server/test_flow.py` checks it. Site rebuilt: 4,177 kills (was 2,449), Cave Yeti 69 / 41 looted.


## 2026-11-24: Crafting profit calculator (/craft/)

Lokiy's website brief, Phase 1: a calculator at forever.lokiy.dev/craft/ (`site/craft/index.html`, static, no
backend). Recipes: Runecloth Bag, Runecloth Reagent Bag, Mageweave Reagent Bag, Red Mageweave Bag, Mooncloth and the
Cerulean, Magenta and Viridian dyes. Bolts (5 cloth) and dyes (2 herbs + vial, made on the alt) use the cheaper of
buying or crafting unless chosen otherwise; reagent amounts and dyes per craft are editable. Shows cost, break-even
(cost ÷ 0.95) and profit at 5s steps after the 5% cut; prices are typed as "3g 22s 50c" and flagged after 12 hours.
Batches tab: saved batches with the price paid per reagent, sales taken from the oldest batch first. Saved in the
browser only, with a JSON backup. Checked against the brief's test craft (4g 36s 93c) and Red Mageweave Bag (~7s).
Leaded and Crystal Vial vendor prices aren't known yet, so they start empty. Footer link from the loot page.
Phases 2-3 (price import, addon upload) are not started.

## 2026-11-24: Recipe database and TSM uploads for the crafting calculator

Lokiy: recipe amounts never change, so they belong in a database and not in the calculator; Wowhead Forever is the
source unless Lokiy says otherwise; TSM files should upload so data from every computer combines, and show on a tab.

New service `craft/` (systemd `forever-craft`, port 8768, data `~/forever-craft-data`): SQLite with the recipes
(filled from `craft/recipes.py`, refilled whenever that file changes) and TSM's accounting from every upload.
`GET /craft/api/recipes` is public; `/craft/api/tsm*` is behind the admin password. A ledger row is kept once with the
most times it was in any single file, so the same or overlapping files from other computers add nothing twice.
Every upload is kept gzipped. `server/cron.sh` backs the data up daily (`craft-<date>.tar.gz`). Installed with
`sudo bash craft/install.sh` (service + Caddy routes, Caddyfile backed up and checked first).

Recipes checked on Wowhead Forever: all ten match, including the Mageweave Reagent Bag (spell 1257443, item 254035:
4 Bolt of Mageweave, 2 Heavy Silken Thread, 1 Magenta Dye, 1 Cerulean Dye), which the brief only had worked out from
a batch. Lokiy's TSM file lists the same reagents for every tailoring recipe. Wowhead shows no items-per-craft count:
1 everywhere (Cerulean Dye 1 seen in game).

`site/craft/index.html`: recipes load from the database, the amount and items-per-craft fields are gone, each
breakdown shows the source and a Wowhead link; saved prices and batches move to item IDs. New TSM tab: upload, totals
(received after the 5% cut, spent, postage, gold), by item, sales, purchases, cancelled/expired, uploads, with a
period and text filter. `craft/test_craft.py` checks recipes, merging, repeat and overlapping uploads, the recipe
check and refused uploads. Lokiy's real file: 146 sales, 72 purchases, 10 cancelled, 1 expired, 2 postage.

## 2026-11-24: Batches found in TSM purchases

Lokiy: detect the latest bought items, see what they were most likely crafted into, and keep that open as a batch while
the items are still in inventory or not sold. The Batches tab now starts with "From your TSM purchases", worked out in
the page from the TSM data: purchases are grouped into rounds (new round after 30 minutes; leftovers carry over up to
7 days); after each round the crafts the materials most likely went into become batches, crafts using more kinds of
material first. Candidates are the database's recipes and every recipe in TSM's list whose product was sold; bolts
and dyes may come from their cloth or herbs; vendor reagents that weren't bought count at the vendor price. A batch's
cost is what was paid for the materials it used. Sales come out of the oldest batch. A batch is open while it isn't
sold out and its items are in stock (newest batch first), or the newest batch's stock materials cover a craft;
otherwise it's under the closed batches (sold out, or not sold but not in stock).

`craft/tsm.py` and `craft/server.py` now also keep each character's inventory (replaced only by a newer save, by
`goldLogLastUpdate`), TSM's recipe list and vendor prices; uploads from before are read again once on start.
`craft/test_craft.py` checks the new data and the save-time rule. With Lokiy's file: 13 batches (5 Green Silk Pack,
8 Runecloth Reagent Bag), 92 bags sold matching TSM, the two 24 Nov rounds open with 24 bags in stock.

## 2026-11-24: Collection page at /collection/

Lokiy: a WoW Forever version of the V+ collection (collection.lokiy.dev, which syncs Lokiy's Google Sheet daily), with
the data read from the game instead of a sheet, at forever.lokiy.dev/collection/, showing recipes, blues & epics and
mounts & pets. Nothing under V+ was touched.

`collection/build.py` reads every TSM upload from the crafting page (`~/forever-craft-data/uploads`), oldest first:
the recipes each character knows (TSM's `crafts` with `players`), profession levels, and items in bags, bank, mail and
the auction house. "First seen" is the first upload something was in; a character's first upload and a profession's
first recipes count as "before tracking". Item names, quality and icons come from Wowhead Forever's tooltip data,
cached in `~/forever-collection-data/items.json`. Output `/var/www/forever/collection/data.json`; `server/cron.sh`
rebuilds it when an upload or the builder is newer, and hourly.

`site/collection/index.html` (same style as the loot and crafting pages): Overview (profession levels, recently
collected), Recipes (filter by profession and character), Blues & Epics (where each is held; items no longer held on
request), Mounts & Pets. Linked from the loot page's footer (`index.html.bak-2026-11-24b` kept).

With Lokiy's one TSM upload: Lokiy, 110 Tailoring recipes (Enchanting's window not opened yet, so none read), 9 blue
and 1 epic item. Checked in a browser. Limits: worn gear isn't in TSM's file; learned mounts and pets are account-wide
and use up their item, so they need the LootTracker Forever addon to save them (not done); Wowhead's list pages refuse
the server, so there are no "missing" lists.

## 2026-11-24: Addon 0.6.0, collection snapshot for the collection page
- `addon/LootTrackerForever/` 0.6.0: a per-character `collection` table (`docs/FORMAT.md`, "Collection snapshot"):
  learned mounts (`C_MountJournal`, else the old companion list), owned companions (`C_PetJournal`, else the old list),
  worn items (slots 1-19, item and quality) and the open profession's recipes, known and not known (`C_TradeSkillUI`;
  the old trade skill window gives known ones only). Read 5 s after login, on NEW_MOUNT_ADDED / NEW_PET_ADDED /
  COMPANION_LEARNED, PLAYER_EQUIPMENT_CHANGED, TRADE_SKILL_SHOW and TRADE_SKILL_LIST_UPDATE. Every call is checked and run
  in pcall, events Forever doesn't know are skipped, a part the game can't read stays unset, another player's linked
  recipe list is ignored.
- `server/validate.py` accepts `collection` (checked field by field) and counts it in the summary. `server/test_flow.py`:
  an upload with a snapshot, four refusals, and the collection build from it.
- `addon/test/harness.py`: new `collection` (modern API: secret names, events read once, professions kept per scan, a
  second character) and `collection_old_api` (old calls, unknown events) tests. lupa isn't on the server: the harness
  ran on the PC (`pip install --target` into a temp folder).
- `collection/build.py`: per uploader the newest approved upload that has a `collection` (`~/forever-data/approved`),
  found token by token without parsing the megabytes of events (about 2 s for a 5.5 MB upload), newest snapshot per
  character. data.json gets `addon`: learned mounts and companions for the account, per character worn blues and epics
  and the recipes not learned (minus any TSM has seen since). `server/cron.sh` also rebuilds after an approval.
  (`build.py.bak-2026-11-24`, `cron.sh.bak-2026-11-24` kept.)
- `site/collection/index.html`: new tab Missing recipes (per profession: skill, known, not learned); Blues & Epics shows
  worn items first; Mounts & Pets lists the learned ones before the unlearned items; mounts and companions counted at the
  top. Without addon data each says how to get it. Checked in a browser with test data. Deployed
  (`/var/www/forever/collection/index.html.bak-2026-11-24` kept).
- Zip at forever.lokiy.dev/admin/ replaced with 0.6.0 (`LootTrackerForever.zip.bak-2026-11-24` = 0.5.1). Not run in
  game yet: Lokiy tests it. No approved upload has a snapshot yet, so the live page shows none.

## 2026-11-24: Collection page, blues and epics bind on equip only
- Lokiy: Blues & Epics lists only bind-on-equip items. `collection/build.py` keeps each item's binding from Wowhead's
  tooltip (`bind`: equip / pickup / use / account / none) in `items.json`; entries cached before have none and are
  fetched again once. Bags, bank, mail, auctions and worn items are filtered; mount and pet items aren't.
- `site/collection/index.html`: says so on the tab; the top counts are "BoE blues" and "BoE epics".
  `server/test_flow.py`: a bind-on-pickup epic in the bags isn't listed.

## 2026-11-24: Collection page, blues and epics bind on equip only
- Lokiy: Blues & Epics lists only bind-on-equip items. `collection/build.py` keeps each item's binding from Wowhead's
  tooltip (`bind`: equip / pickup / use / account / none) in `items.json`; entries cached before have none and are
  fetched again once. Bags, bank, mail, auctions and worn items are filtered; mount and pet items aren't.
- `site/collection/index.html` says so on the tab; the top counts are "BoE blues" and "BoE epics".
  `server/test_flow.py`: a bind-on-pickup epic in the bags isn't listed.

## 2026-11-24: TSM sale prices are already after the 5% cut

Checking cancel times, Claude found that TSM saves an auction sale's price after the 5% cut: every Runecloth Reagent
Bag sale ÷ 0.95 is a price Lokiy posted at (4g 64s 55c in TSM = listed at 4g 89s), and no sale equals a posted price.
`site/craft/index.html` took the cut off again, so received, profit and average sale on the TSM tab and the batches
found in TSM purchases were 5% low. Now "Received" is TSM's price as it is, the Sales view shows "Listed at" (÷ 0.95
for auction sales) and "Received", and a batch's "if the rest sells" uses the listing price. Lokiy's first batch of
20 bags: received 78g 36s 55c (was shown as 74g 44s 72c).

## 2026-11-24: Addon 0.6.1, transmog progress on the collection page
- Lokiy asked to keep track of transmog; chosen: progress per slot. Forever has transmog (opt-in at the transmogrifiers,
  appearances collected even with it off: fan guides, not checked in game), but whether addons can read the collection
  isn't known until 0.6.1 runs in game.
- `addon/LootTrackerForever/` 0.6.1: `collection[guid].transmog` = per category (1-40) `cat`, `name`, `have`, `total`
  from `C_TransmogCollection`, guarded like the other parts (no API: left out). Read 5 s after login and 5 s after
  TRANSMOG_COLLECTION_UPDATED (optional event). `docs/FORMAT.md` updated.
- `server/validate.py` accepts it (counts may be 0). `collection/build.py`: `addon.transmog` from the newest snapshot
  that has one. `site/collection/index.html`: Transmog tab (a meter per slot, account total) and an Appearances count.
- Tests: harness (counts, a secret name, a category that errors, the event read once, none on the old API), test_flow
  (a snapshot with transmog, a refused negative count, the build). Page checked in a browser with test data.

## 2026-11-24: Crafting calculator: recipe database of all Tailoring, Enchanting and Alchemy recipes
- `craft/catalog.json`: all 826 recipes in WoW Forever for the three professions (414 Tailoring, 229 Enchanting,
  183 Alchemy) from Wowhead Forever's profession lists, with reagents, amounts, items per craft, skill, where they're
  learned, and Wowhead's average AH price per item. All 110 recipes Lokiy knows in game (TSM) match it exactly.
- `craft/import_wowhead.py` rebuilds it from lists saved in a browser (Wowhead refuses scripts; steps in the file).
- `craft/server.py`: `catalog*` tables refilled when the file changes, public `GET /craft/api/catalog`, and TSM
  uploads are now checked against every recipe in it, not only the calculator's.
- `site/craft/`: new "All recipes" tab: cost, sale price and profit for every recipe, sorted by profit, filters for
  profession, learnable, priced and "recipes I know". Prices: vendor, your price, your latest TSM purchase or sale,
  then Wowhead's average (marked ≈ as rough). Reagents count as crafted when that's cheaper.

## 2026-11-25: Crafting calculator: price history
- `site/craft/`: every price change (Prices tab, a craft's breakdown, All recipes) keeps the old price, when it was
  set and when it changed. The Prices tab shows each item's last shift (▲/▼ amount and %), a per-item list behind
  "n changes", and all changes newest first below the table. Saved in the browser with the prices and included in
  backups; the reset button doesn't add entries.

## 2026-11-25: Crafting calculator: TSM uploads update prices
- `craft/tsm.py` + `server.py`: TSM's auction sale hints (Lokiy's own auction posts: item, stack, buyout each, time)
  are read and kept in a `postings` table; existing uploads are read again once (user_version 2).
- `site/craft/`: when the TSM data loads (after an upload, or on opening the page once signed in), an item's price
  is replaced by the newest of your AH purchase, auction sale (listing price) or auction post when that is newer
  than the saved price. The old price goes to the price history, tagged with where the new one came from; a price
  typed later wins again.

## 2026-11-25: Crafting calculator: server-saved prices, What to craft, Skill-up, missing recipes
- Prices, price history, batches and sales are saved on the server once a browser has signed in
  (`/craft/api/tsm/state`, versioned; two computers' changes are merged instead of overwritten). A browser's existing
  data was sent up the first time.
- New "What to craft" tab: for every recipe you know, profit each, sales and sell-through over 14 days, what's on the
  AH and in your bags, how many to make for 1/3/7 days of sales and profit a day; plus profitable recipes not sold yet.
- New "Skill-up" tab: cheapest path between two skill levels per profession at current prices (expected crafts per
  step, materials shopping list, trainer costs), using Wowhead's skill colours (now kept in catalog.json).
- Recipe database: 8 recipes Wowhead has patterns for but leaves out of its profession lists were added (Stormcloth
  set, Greater Holy Protection Potion, Draught of Water Walking): 834 recipes. Left out: the six Slime "Adaptive"
  patterns (no recipe data on Wowhead) and two Season of Discovery formulas.
- Dyes: 1 per craft, confirmed by Lokiy.

## 2026-11-25: Crafting calculator: cooldown recipes left out of Skill-up
- All 834 recipes' Wowhead tooltips checked for a craft cooldown: Mooncloth and 13 alchemy transmutes have one.
  `import_wowhead.py` keeps them as `cooldown` in catalog.json (new column); the Skill-up tab leaves them out and
  All recipes shows the cooldown in a recipe's details.

## 2026-11-25: Crafting calculator: profession levels, profit per item, starter recipes, data age, phone layout
- `craft/tsm.py` + `server.py`: each character's profession levels (TSM's playerProfessions; the trade link with its
  player ID isn't kept) in a new `professions` column; existing uploads read again once (user_version 3).
- Skill-up starts from your character's real level (e.g. Lokiy Tailoring 260/300) until you type another.
- Batches: "profit each sold" per batch and a "profit per item, all batches" table (open and closed).
- Recipe database: recipes Wowhead lists without a source at skill 20 or lower are "Starter" (they come with the
  profession); Skill-up uses them, which closes Enchanting's 1–9 gap.
- TSM, What to craft and Batches show when each character's TSM data was saved, with a warning past a day.
- Tighter layout on phone screens; header text says prices are saved on the server once signed in.
- `docs/TODO.md` 7.6: make the GitHub repo private (Lokiy, at home).

## 2026-11-29: Addon 0.7.0, combat log kept on, with a warning when it's off

Plan: `docs/TODO.md` step 8 (the game's combat log file names every mob that died, dungeons included; Chronicle Forever
works that way). Lokiy: combat logging always on at login, keep Chronicle Companion, and a warning if they clash.
- `addon/LootTrackerForever/` 0.7.0: after login and each loading screen (`PLAYER_ENTERING_WORLD`,
  `ZONE_CHANGED_NEW_AREA`) `LoggingCombat(true)`, only when it's off, repeated up to 45 s (Forever ignores it right
  after loading; Chronicle Companion switches it off on leaving an instance and retries until 30 s). Inside
  instances it's left to Chronicle Companion when that's loaded. Battlegrounds aren't logged. Every 30 s a check:
  off twice in a row where it should be on → turned on, the window's new third line says "Combat log OFF (see chat)"
  in red when it can't, and chat warns once. `/ltf log` turns all of it off (`settings.log = false`) and back on.
- `addon/test/harness.py` `combat_log`: on at login, a clash outside (one warning), an instance with and without
  Chronicle Companion, a battleground, `/ltf log`.
- Installed in Lokiy's game folder (it had 0.5.1 from 11-08: 0.6.0 / 0.6.1, the collection snapshot, come with it;
  0.5.1 kept in the Forever hub's `logs\addon-backup-0.5.1-2026-11-29\`) and as the /admin zip (0.6.0 zip in
  `~/forever-backups/zips/`). Not run in game yet (TODO 8.2b).

## 2026-11-29: Combat log uploads: every mob that died, dungeons included

TODO 8.3–8.6, Lokiy's go. Format and counting: `docs/FORMAT.md` "Combat log uploads".
- `site/upload/combatlog.js` (new): reads a `WoWCombatLog-*.txt` in the browser, in pieces, and keeps one death per
  creature that had `UNIT_DIED` and `PARTY_KILL` (NPC ID, name, its real GUID, time, zone / instance from
  `ZONE_CHANGE`), not in battlegrounds; finds the player's own GUID and name; refuses non-Forever builds.
  `site/upload/index.html` accepts `.txt`, shows the reading progress and uploads only that (4–97 KB for Lokiy's
  25–35 MB logs), with a guide paragraph.
- `server/validate.py`: `via = "combatlog"` files hold only `death` events with `log:<creature GUID>` ids whose NPC
  matches, nothing else at the top or per event, a `combatlog-1.6x` build; deaths count as kills in the summary.
  `death` is refused in addon files.
- `server/build_site.py`: deaths are split off; their instance takes the addon's name for that ID; `match_deaths`
  pairs each with an addon kill of the same NPC (±10 s) or a looted corpse without a kill (up to 300 s later); the
  rest add to the mob's Kills (`seen`), the instance's mobs (`kills`) and its new `kills`; `totals.logDeaths`.
  Never in the drop-rate basis or a player's kills. Mobs get names from the logs where the addon had none.
- `server/preview.py` and `site/admin/`: the preview lists a log's mobs as "N died".
- `site/index.html`: Instances get a Kills column, their mob list shows killed and looted; the note says where
  dungeon kills come from.
- Tests: `server/test_combatlog.js` (new, node), `server/test_flow.py` (upload twice, matching, renamed instance,
  battleground, 5 refusals). Trial build with Lokiy's 5 logs on a copy (not uploaded): Scarlet Monastery 454 looted
  → 1,219 kills, The Drowned City 66 → 369; in the logged sessions 327 of 332 looted corpses matched a death.
- Deployed: pages (`~/forever-backups/pages-2026-11-29b/`), site rebuilt. Checked in the browser: the reader on a
  made-up log, the Instances tab.

## 2026-11-29: Addon 0.7.1, logging back on after fights, a record of switches; looted corpses are kills

In play with 0.7.0: logging went off without a loading screen (Badlands 15:31–15:38, Tanaris from 18:21) and the
30 s check couldn't turn it back on ("can't be turned on"), while turning it on right after zone changes worked.
Guess: the game refuses it during a fight. Also, Badlands elementals Lokiy looted had no kill record (the game named
no killer, someone else's killing blow), and Lokiy wants looted corpses to count.
- `addon/LootTrackerForever/` 0.7.1: the check runs every 10 s (warning after 3 in a row, 30 s); a try that fails
  during a fight is repeated on `PLAYER_REGEN_ENABLED`; the warning says which case it is. `settings.logHistory`: the
  last 40 switches (`what` off / on / failed / back / login, `by` login / zone / check / fight, `combat`, `inst`,
  `zone`; a failure repeated is one entry with `n`), to find what really turns it off.
- The window's Kills also count a corpse looted with no kill record, once, open world only (in dungeons every kill
  is already counted, hidden); worked out the same way from the saved events at login.
- `server/build_site.py`: a player's Kills (Characters tab) the same. Mob kills and drop rates already counted
  looted corpses.
- Tests: harness `combat_log` (10 s checks, a fight blocking it, then on after the fight, the record) and new
  `looted_kills`; `test_flow.py` (Tester: 8 kills). Installed in Lokiy's game folder, /admin zip (0.7.0 zip in
  `~/forever-backups/zips/`), site rebuilt.

## 2026-11-29: Crafting calculator: auction prices from CraftProfit
- Lokiy's go-ahead (via the Forever chats): take auction prices from CraftProfit's save file, keep TSM's for sales,
  posts and gold. TSM only knows Lokiy's own trades; CraftProfit's AH scan has every listed item (1,089 on 29 Nov).
- `craft/craftprofit.py`: reads `CraftProfit.lua` as data, unpacking CraftProfit's packed form (base 36, `packed = 2`;
  mirrors its `Core.lua` UnpackDB), only the prices of the Auction House scanned last. Per item: market value unless
  it is more than a day older than the lowest buyout, else the lowest buyout, with its scan time (in Lokiy's file 381
  of 503 market values were 2-4 days older than the buyout: CraftProfit only refreshes them in its depth scan). A newer
  `packed` version or over 2% unknown entries refuse the upload with a message, so a CraftProfit update can't turn into
  wrong prices. Names, known recipes and the shopping list are never kept.
- `craft/server.py`: `POST /craft/api/tsm/craftprofit` (behind the admin password through the existing
  `/craft/api/tsm*` rule: no Caddy change), tables `cp_prices` (newer price wins) and `cp_uploads`, file kept in
  `uploads/`; `GET /craft/api/tsm` returns the prices under `craftprofit`. The upload code is shared with the TSM one.
- `site/craft/`: a "Upload CraftProfit prices" box on the TSM tab with the scan's age. All recipes (and What to
  craft, Skill-up): CraftProfit's price after vendor and your own prices, before TSM and Wowhead, labelled "AH <age>"
  (hover: market value or lowest buyout, when scanned). An upload sets a calculator price when it is newer than the
  saved one, into the price history ("CraftProfit market value" / "lowest buyout"), like TSM uploads.
- Tests: `craft/test_craft.py` (a made-up packed file: market value vs a stale one, newer wins, an older file changes
  nothing, refused: newer format, unknown entries, the TSM file, no prices, another website; no names in the answer).
  Checked with Lokiy's real file on a throwaway copy of the service through an SSH tunnel: 122 market values, 967
  lowest buyouts, "AH" labels on All recipes. Deployed: page (live copy in `~/forever-backups/craft-index.html.bak-2026-11-29`),
  service restarted by its PID.

## 2026-11-29: Crafting calculator: cooldown reagents at their price, not their craft cost
- Lokiy: Mooncloth showed as 1g 51s "craft" in recipes that need six of it, while it sells for 66g 69s. A recipe with
  a cooldown (Mooncloth: 3.96 days; 14 recipes, mostly transmutes) can't make the reagents at that price, and each
  one could be sold instead. `site/craft/` `catUnit` (All recipes, What to craft, Skill-up): a reagent from a cooldown
  recipe counts at its buy price whenever it has one; crafting only when nothing else prices it. Mooncloth Circlet
  (6 Mooncloth): cost 14g -> 405g 93s, profit -249g instead of +141g. The calculator tab was right already (Mooncloth
  is a product there, not a craftable reagent).
- Checked on a throwaway copy of the service with the live database; page deployed (live copy in
  `~/forever-backups/craft-index.html.bak-2026-11-29b`).

## 2026-12-12: Addon 0.7.2, combat log switching removed

Lokiy: the switching (0.7.0 / 0.7.1) broke their raid logs. Removed completely: LootTracker never calls
`LoggingCombat`. Gone: the logging block (retries after loading screens, the 10 s check, the retry after fights,
`settings.logHistory`), the window's third line (back to 62 px), the `PLAYER_ENTERING_WORLD` /
`ZONE_CHANGED_NEW_AREA` / `PLAYER_REGEN_ENABLED` handlers and `/ltf log`. At login 0.7.2 clears `settings.log` and
`settings.logHistory`. Kept: looted corpses counted as kills (0.7.1), and combat log uploads on the site (they read
whatever log the game wrote, switched on by Lokiy or Chronicle Companion).
- `site/upload/index.html`: the guide no longer says the addon keeps logging on, and says where Chronicle Sidekick
  moves logs (`_forever_\ChronicleSidekick\`).
- `addon/test/harness.py` `combat_log`: login, loading screens, a fight, timers and `/ltf log` call `LoggingCombat`
  0 times, and the old settings are cleared.
- Installed in Lokiy's game folder and as the /admin zip (0.7.1 zip in `~/forever-backups/zips/`).

## 2026-12-13: Crafting calculator: every alchemy recipe, current amounts, who knows what
Lokiy: "all alchemy recipes in there so that I can calculate which recipes will be worth crafting."
- The recipe database already had alchemy (185, Wowhead Forever 25 Nov), but Wowheads Forever data has changed

## 2026-12-13: Crafting calculator: every alchemy recipe, current amounts, who knows what
Lokiy: "all alchemy recipes in there so that I can calculate which recipes will be worth crafting."
- The recipe database already had alchemy (185, Wowhead Forever 25 Nov), but Wowhead's Forever data has changed
  since: refreshed the alchemy part (`craft/catalog.json`, 186 recipes). New: Blessed Moonwell Water (spell 1277779,
  quest). About 30 recipes changed, mostly smaller amounts: the four 300 flasks need 20 + 6 herbs instead of 30 + 10,
  Major / Superior Mana Potion 2 + 1 / 1 + 1, several Forever elixirs one herb less and Crystal Vial instead of
  Imbued Vial; skill levels of the Discolored Healing Potions and Alchemist's Stone (275) moved. Tailoring and
  Enchanting were left as they were (still 25 Nov).
- `craft/import_wowhead.py --merge alchemy.json`: refreshes only the professions given and keeps the rest. The
  browser tool hands back only ~1000 characters at a time, so the list was read in a compact form (spell, skill,
  colours, product, reagents, source, training cost, base 36) and turned back into Wowhead's form.
- Who knows which recipe: `server.py` keeps a `known` table (spell, first name, TSM / CraftProfit) from TSM's
  `players` per recipe and CraftProfit's `learned` list per character (`craftprofit.py read_learned`); `GET
  /craft/api/tsm` returns `known` = {spell: [names]}. Old uploads were read again once (database version 4). The
  CraftProfit reader still keeps nothing else (no shopping list or settings). Udolamin's alchemy recipes are as of
  the last uploads (29 Nov).
- `site/craft/` All recipes: the names of the characters who know a recipe instead of "known" (also on Skill-up); a
  cooldown mark on transmutes and Mooncloth (profit is per cooldown); column headers sort (recipe, skill, cost, sells
  for, profit), plus "Sells for" in the sort list; "part missing" on a cost with an unpriced reagent and "no price"
  when there is nothing to sell at, with the count of recipes hidden for that; a recipe without an item says
  "no item" (it said "enchant" for alchemy too); "only learnable" keeps recipes a character knows; up to 300 rows at
  once (all of one profession). Profession, sort and the three filters are remembered in the browser. Skill and Cost
  sort low first, and now say so (they said "high first").
- `craft/test_craft.py`: TSM players and CraftProfit learned end up in `known` by first name; the shopping list still
  doesn't leak. Passed on the server. Database backed up first (`~/forever-backups/craft.db.bak-2026-12-13`),
  service restarted by its PID, page checked in Chrome.

## 2026-12-13: What to craft: every recipe your characters know
- Lokiy asked for What to craft to be up to date after the alchemy refresh. It only used TSM's recipe list; now it
  takes every recipe in `known` (TSM and CraftProfit together, as on All recipes): 206 craftable items instead of
  192, alchemy 12 instead of 9. Each row says who knows the recipe and shows the cooldown where there is one; the
  note says a character's list updates only after they open the profession window and the files are uploaded again.
- Lokiy's CraftProfit upload of today (1591 prices) held only Lokiy's recipes, so Udolamin's alchemy list is still
  the one from 29 Nov (12 recipes).

## 2026-12-19: Instances tab like lokiy.dev/loot's
- Lokiy asked for an instance view like the V+ one: each instance on its own, with mob kills and drops.
- `server/build_site.py`: `count_runs` now returns each run (start, end, characters) instead of a count. New
  `run_list` gives every run its time, characters, bosses killed, wipes, kills (looted corpses plus its combat log deaths
  the addon had no record of, via `match_deaths`' new third value), gold, loot and killed mobs. A record up to
  `RUN_SLACK` (2 minutes) outside a run still belongs to it. Per instance: `runList` (newest first), `avgSecs`, `last`,
  `chests` (objects looted there), and `drops` now holds every item of every quality with `count`.
- `site/index.html`: the Instances tab is a card per instance: chips (runs, average time, kills / gold per run, boss
  kills, chests, last run), a loot table with a per-run rate and bar (8 rows, Show all), bosses (kills, wipes, best
  time), the 8 most killed mobs, and the last 5 runs (Show all), each opening to its loot, bosses and kills. Loot
  quality filter (All / Green+ / Blue+ / Epic), sort (most runs / latest run / name), and the filter box searches
  instance, boss and mob names.
- `server/test_flow.py`: Ragefire's three runs, each with its own kills, bosses and loot.
- loot.json grows from 0.85 to 1.06 MB. An instance known only from a combat log (no addon records there) has no runs.

## 2026-12-19: Who got what, per run
- Lokiy wants to see which player in a raid got each item. The addon already saves every loot chat line as a `got`
  event with the receiver's name (everyone in the group, since 0.2.0), so no addon change: the site never used them.
  No `won` lines are in any upload so far (Forever's roll results arrive as "receives loot" lines); they are read the
  same way if they ever come.
- `server/build_site.py` `run_list`: each run gets `got` (item, quality when known, count, who). Two uploaders in
  one group see the same line: counted once (same receiver, item and count within `GOT_MATCH`, 5 s).
- `site/index.html`: an opened run shows "Who got what" (item, player, count), the uploader's own characters in their
  class colour; runs without chat lines keep the corpse loot list. The run's notable items come from it too. An item
  only seen in other players' lines has no quality in loot.json, so it shows at every quality filter.
- `server/test_flow.py`: another player's line and the uploader's own in Ragefire's first run.
- loot.json 1.06 -> 1.9 MB (sent compressed).

## 2026-12-19: Overview tab like lokiy.dev/loot's, item qualities from Wowhead
- Lokiy asked for an overview like the V+ one. `site/index.html`: a new first tab, Overview (the default):
  - Recent drops: who received each item (Green+ / Blue+ / Epic, Epic by default; 15, Show all), the mob for the
    uploader's own drops, the instance or zone. New epics: each epic's first drop, newest 5. Recent runs: the last
    6 runs, with their blue+ items as icons. Best paying mobs: gold per looted corpse (looted 10+ times). Facts: rarest
    blue+ find (mobs looted 20+ times), most killed mob, most run instance, most killed boss.
  - Instance names there open that instance's card on the Instances tab. The filter box is hidden on the Overview.
  - The top stats now read like V+'s: kills and corpses looted, gold, blues and epics (from the drop feed), instance
    runs and chests opened.
- `server/build_site.py`: `recent` (`recent_drops`): the loot chat lines of everyone in the group, each line once
  (`GOT_MATCH`), plus Wowhead Looter uploads' looted items. All blue and better, and the newest 300 greens
  (`RECENT_GREENS`).
- Loot chat lines save only the item ID, so items only other players got had no quality (376 of them, Head of Onyxia
  among them). New `server/item_quality.py` looks each up once at Wowhead's tooltip service (the public data the
  page's tooltips already load; only item IDs are sent) and keeps `~/forever-data/quality.json`; `build_site.py`
  fills missing qualities from it. Run by hand: `python3 server/item_quality.py`, then rebuild. Not in cron.sh yet.
- `server/test_flow.py`: the drop feed (an own line gets its mob; an item of unknown quality stays out).
- loot.json 1.9 -> 2.0 MB.

## 2026-12-19: Item qualities looked up by cron
- Lokiy: yes, automatically. `server/cron.sh`: after each rebuild, `item_quality.py` looks up new item IDs without a quality (at most 200 a run, its result line in build.log) and, if it looked any up, rebuilds once more. Tested both ways on the server (nothing new; one item removed from the cache: looked up again and rebuilt).

## 2026-12-22: Known recipes from Tradebook; crafting and collection on one page (/crafting/)
- Lokiy asked to combine the crafting site with the collection site and to use the addon Tradebook for all known recipes.
- **Wrong since 2026-12-13, fixed:** CraftProfit's `learned` list, used for "known by", has recipes the character doesn't
  know (178 for Lokiy, 1 for Udolamin, checked against Tradebook; Enchant Weapon - Crusader among them). It showed names on All
  recipes and counted them on What to craft and Skill-up. `known` now comes from TSM and Tradebook only: 407 recipes
  (Lokiy 389, Udolamin 24). Database backup from before: `~/forever-backups/craft.db.bak-2026-12-22`.
- **Recipe amounts:** Blizzard lowered the reagents of 119 of the recipes here (101 Tailoring, 18 Enchanting) between
  26 Nov and 13 Dec (seen in the TSM uploads; Wowhead shows the new ones). `catalog.json` and the calculator
  (`recipes.py`) had the old ones: Runecloth Bag no longer needs dyes, Runecloth Reagent Bag 4 bolts instead of 5,
  Mageweave Reagent Bag 2 instead of 4. Batches bought before 1 Dec still count with the old amounts (new page only).
- `craft/tradebook.py` + `POST /craft/api/tsm/tradebook`: reads Tradebook.lua. `collection/build.py` reads the same
  uploads: exact recipes, levels (Udolamin's Alchemy 225, TSM said 150) and cooldowns in `data.json`.
- `craft/import_tradebook.py`: the game's recipe list from Tradebook into `catalog.json`: 165 recipes added (Cooking, First
  Aid, Fishing, a few others), 17 Season of Discovery ones removed, where to learn each, 41 vendor prices. 983 recipes.
- New page `site/crafting/index.html`, at **/crafting/** until Lokiy has checked it: Overview (levels, cooldowns, recently
  collected), Recipes (known and missing in one list, by profession and character, with cost and profit), What to craft,
  Skill-up (also Cooking and First Aid), Collection, Sales and prices (sign-in: one upload box for the three files,
  calculator, prices, batches, TSM data). Same saved prices and batches as /craft/ (same browser key and server state).
  The old pages' `#` names work on it (`#missing`, `#calc`, ...). /craft/ and /collection/ are unchanged.
- The `server.py` part (Tradebook uploads, "where to learn") needs a service restart. Lokiy's first Tradebook file was
  loaded with the new code on a second port, so the known recipes were right before that.
- Tests: `craft/test_craft.py` (Tradebook upload, refusals, CraftProfit's list ignored), `server/test_flow.py` (first-seen
  dates across TSM and Tradebook, cooldowns). Page checked on a local copy with Lokiy's data, signed in and not.

## 2026-12-22: /craft/ and /collection/ replaced by /crafting/
- Lokiy: replace the old pages. `site/craft/index.html` and `site/collection/index.html` are now redirects to /crafting/
  that keep the `#tab`; the loot page links to /crafting/. `/collection/data.json` and `/craft/api/` stay where they are.
  The old pages are in git (last at b7db712).
- Service restarted by Lokiy the same day: Tradebook uploads and "where to learn" are on.

## 2026-12-22: One menu, item pages with search, one upload box
- Lokiy asked how to tie the Forever pages together and picked these three.
- **Menu:** `site/shared/site.js` + `site.css`, the first script on every page: Loot, Crafting & collection, Upload, and the
  item search. Item names and item links on every page come from it (`Site.link`); hovering still shows Wowhead's tooltip.
- **Item pages:** `site/item/index.html`, `/item/#<item id>`: who drops it (mobs looted at least 10 times first), instances,
  gathering, what it disenchants into, recent drops, recipes that make or use it with who knows them, who has it. Signed in
  also the AH price, your sales, purchases and stock. Recipes link to `/crafting/#recipe-<spell>`.
- **Names:** `server/item_index.py` writes `/items.json` (name and quality of every item in the public loot, collection and
  recipe data; nothing from the private TSM data). Lookups are kept in `~/forever-data/item-names.json`.
  Test: `server/test_item_index.py`.
- **Upload:** /upload/ takes every file at once (LootTracker, Wowhead Looter, combat log, TSM, CraftProfit, Tradebook) and
  tells them apart by content. Loot files need the upload code, the crafting files the admin password; the services
  and the review are unchanged. The crafting page's own Upload tab is gone, `/crafting/#upload` goes to /upload/.
- Loot page: the filter also finds items by name (it only knew IDs), tabs have addresses (`#items`, `#instances:Stratholme`).
- Checked on a local copy with Lokiy's real files; the server's checker accepts the current LootTrackerForever.lua.
- `server/cron.sh` rebuilds `/items.json` by itself (Lokiy's OK, same day): when the loot, collection or recipe data is
  newer than it, at most 100 Wowhead lookups a run. Each run writes an "item index" line to `~/forever-data/build.log`.

## 2026-12-22: What a dungeon run is worth
- Lokiy picked this from the list of next improvements. On the loot page's Instances tab, signed in only (the prices are
  private; loaded from `/craft/api/tsm`): a table of every instance with its typical run, value per hour and best run,
  a "worth" on each run with its coins, Auction House and vendor parts and top items, and a sort by worth per hour.
- A run's value = its coins + what the uploader's characters received (loot chat lines; the corpse loot where there are
  none). An item counts at the better of the Auction House (CraftProfit's price, else the latest TSM sale, at most 30 days
  old, minus the 5% cut) and the vendor's price. Typical = the median over runs of 10+ minutes and 10+ kills, so one
  lucky drop (a 400g staff in Scholomance) doesn't set it; per hour = that value over the median time.
- `build_site.py`: each run has "de", the uploader's disenchants during it (116 so far). Their shards are in the loot
  lines too, so the item that went in is left out; shards of an item from outside the run don't count.
- `item_index.py`: `/items.json` also has each item's vendor sell price, from Wowhead's tooltip (all 3,665 items looked up
  once). The item pages show it.
- `site.js`: `Site.sell`, `Site.signedIn`, `Site.getPrivate`, used by the item pages too.
- Tests: `test_flow.py` (a disenchant inside a run), `test_item_index.py` (sell prices). The page's numbers for the nine
  instances with 3+ runs match a separate calculation in Python.

## 2026-12-22: Stratholme and Blackrock Spire split into their two sides
- Lokiy asked for it. They show as Stratholme (Live) / Stratholme (Undead) and Lower / Upper Blackrock Spire everywhere
  on the loot site: runs, loot, mobs, bosses, times, worth. Typing "Stratholme" still finds both.
- `build_site.py`, `SIDES` (instance ID -> each side's encounter IDs) and `split_sides()`: a run belongs to the side whose
  bosses were fought. A single boss of the other side is a detour (Magistrate Barthilas on two live runs). A run that did
  both (2 of 10 in Stratholme, 2 of 8 in Blackrock Spire) becomes two, cut at the longest pause between the last boss of
  one side and the first of the other. Without a known boss a run keeps the dungeon's own name.
- A boss is listed under its own side, also when a run on the other side killed it.
- Checked on the real data: corpses, items, coins, chests, kills and boss kills of the sides add up to the old totals;
  every other instance is unchanged. Another dungeon can be split with one more entry in `SIDES`.
- Tests: `server/test_sides.py`.

## 2026-12-22: Scarlet Monastery by wing, Stratholme after Balnazzar, resets
- Lokiy asked for the first two. Scarlet Monastery shows as (Graveyard), (Library), (Armory) and (Cathedral). A wing can
  have one boss, so here one boss is enough for a part of its own (`DETOUR` lists the dungeons where it isn't).
- Stratholme: everything after Balnazzar, from the next kill on, is an undead run, except the tier 0.5 bosses Jarien and
  Sothos: the run stays live up to them, and what comes after is undead. They aren't in any upload yet, so
  their encounter IDs aren't known: they are recognised by NPC, chest or name.
- `split_repeats()`: a boss that dies twice means a reset, but the new run used to start at that boss, with its trash
  still on the old run (two Cathedral runs of 53 and 10 minutes were 22 and 29). It now starts after the longest pause
  between the two kills. This also corrects back-to-back runs in Scholomance, Blackrock Depths, Ruins of Lordaeron,
  Wailing Caverns, Dire Maul, Shadowfang Keep, The Drowned City and Alcaz Prison.
- Checked on the real data: the parts' loot, coins, kills and bosses add up to the old totals.
- Tests: `server/test_sides.py`.

## 2026-12-30: "Disenchanted into" in Who got what and recent drops
- Lokiy asked whether the site can tell which items they disenchanted. The addon has recorded it exactly since 0.5.0
  (the Disenchant cast, the bag item clicked just before it, the materials from the loot window), so this is site
  only: no addon or upload change. Forever's group loot has only Need, Greed and Pass, so there's no Disenchant roll
  to record.
- `server/build_site.py`: `disenchant_links` links an uploader's own loot chat line to their later disenchant of that
  item (the newest unlinked line of the same item before it; other players' lines never). `run_list` and
  `recent_drops` add `deInto` ([{id, count}]) to such lines. On the live data: 187 run lines and 114 recent drops,
  e.g. Kilt of Eternal Devotion (The Barrow Deeps, 12-29) into Malleable Essence of Nature and Nexus Crystal.
- `site/index.html`: "disenchanted into ..." under the item in an opened run's Who got what and in the Overview's
  drops.
- `server/test_flow.py`: Ragefire's item 14148 and its disenchant into 2 of 14343; another player's line stays
  unmarked.

## 2026-12-30: No login box on the loot, item and upload pages
- Lokiy got a login box on every visit to forever.lokiy.dev and had to press Cancel. Not Caddy: only `/admin*` and
  `/craft/api/tsm*` have a password. Since "What a dungeon run is worth" (2026-12-22) these pages loaded the private
  prices by themselves in a browser that had signed in once; when the browser no longer had the password, that request
  made it ask.
- `site/index.html`, `site/item/index.html`: prices load from their Sign in button only. `site/upload/index.html`: the
  crafting files' last upload dates load from a new "show" link, or after uploading such a file. `site/shared/site.js`:
  `signedIn` is no longer exported; the remembered sign-in is for the crafting page only, which still loads by itself.
- The cost: run values and item prices take one click per visit, also while the browser still has the password.
- Tested against a local stand-in with a remembered sign-in: the old loot page asked for private data on opening, the
  three new pages didn't, and Sign in / "show" still loaded everything.

## 2026-12-30: Item database (/db/)
- Lokiy asked for a personal item database: everything seen in the uploads, built like the Vanilla+ database (db.lokiy.dev) with
  its weak points fixed. The page's layout and filters follow it; no Vanilla+ data is used.
- **The list, `site/db/`:** every item seen, also what only group members got. Filters for quality, type, slot, class, place,
  source, level, item level, binding, stats and what became of it; sortable; the address keeps the search. The name box also
  finds mobs, chests and zones, matches every word in any order and ignores apostrophes.
- **Item pages, `site/item/`:** the item's tooltip and a "Seen in the uploads" card (how often, first and last, who got it,
  disenchanted into what); "Seen dropping" lists the latest 60 records of every quality. Prices and sales moved to the bottom, still
  loaded by their Sign in button only. Menu: "Database".
- **`server/build_db.py`** uses `build_site.py`'s events, dungeon parts and disenchant links without changing it. A loot chat line
  within 10 s before to 180 s after a loot window with that item is the same drop; a line without one is "Group loot" (someone else
  opened the corpse, or the source wasn't recorded).
  - Two of an item on one corpse count as one corpse in its chance. `loot.json` counts them twice there, so six mob / item
    counts differ from the loot page, which shows a few above 100%.
  - The addon's `from` of a disenchant is sometimes wrong (Linen Cloth "disenchanted" three times). Items that can't be
    disenchanted are left out here; the loot page still lists them.
  - Parsed uploads are kept in `~/forever-data/db-parsed/`: reading them takes about a minute, the rest a few seconds.
  - The output is staged and copied over with rsync, only changed files. Not `-a`: that gives unchanged files a new time, and
    browsers would fetch them again.
- **`server/wowhead_details.py`:** tooltips of 3,249 items and names of about 1,600 mobs and objects, looked up once at Wowhead
  with a pause, kept in `~/forever-data/wowhead-details.json`; after that only new ones.
- "What became of it" says "no record" for anything but a disenchant: the addon doesn't record vendoring, mailing or selling, and
  TSM's sales can't be tied to one drop.
- Test: `server/test_build_db.py`. Mob counts compared with `loot.json` for every item: the same but for those six.

## 2026-12-30: Impossible disenchant items ignored, a corpse counts an item once
- Found by the /db build, approved by Lokiy. The addon took the last bag item clicked before a disenchant *finished* for
  the one that went in, so a click during the cast put the wrong item in (Linen Cloth). The 2026-12-30 entry's "exact"
  was wrong. The addon side is fixed in 0.7.3; this corrects the data already uploaded (the uploads stay as they are).
- `server/build_site.py` `drop_wrong_disenchants`, at the end of `events()` so /db gets it too: the item becomes "not
  recorded" when it's grey or white, when its Wowhead tooltip has no equipment slot, or when the materials don't fit its
  quality (dust / essence from a blue or epic, a Nexus Crystal from a green). Unknown quality or tooltip: kept. A wrong
  item that could have been disenchanted, with fitting materials, can't be told apart. Live data: 25 of 343 cleared,
  9 "disenchanted into" labels gone (187 -> 178).
- Mob drops count once per corpse (`times`): a boss dropping two of an item passed 100% (5 mob / item pairs, now 0).
  `count` still has every one.
- New `server/test_disenchants.py`. `test_flow.py`: Hogger's cloth is 7 drops from 7 corpses (one was looted twice), not 8.

## 2026-12-30: Addon 0.7.3, a disenchant's item is the one clicked when the cast starts
- Approved by Lokiy. Until now the last bag item clicked before the cast *finished* was taken (about 3 seconds later), so
  a click on something else during the cast was recorded instead.
- New `UNIT_SPELLCAST_START` handler: the item is the one clicked at most 2 s before the cast starts (`START_WINDOW`).
  Nothing clicked by then: not recorded, rather than a guess. A cast whose start wasn't seen works as before 0.7.3.
- Harness: `disenchant_item` (0.7.2's code fails it, recording the cloth), secret values for the new event.
- Installed in Lokiy's game folder and as the /admin zip (0.7.2 zip in `~/forever-backups/zips/`). Confirmed in game
  by Lokiy the same day (TODO 8.8).

## 2026-12-30: The item database updates by itself
- Lokiy's OK. New last step in `server/cron.sh`: when `loot.json`, the tooltip cache or the database's own scripts are newer than
  `/db/data/items.json`, it runs `build_db.py`, then `wowhead_details.py` for at most 100 new items, mobs or objects; the next
  run builds what they added, until nothing is left. The crontab is unchanged.
- It's the last step with a time limit on both scripts, so a failure or a slow answer can't hold up the site build, the item
  names or the backups. Tried in a throwaway folder: new data, items left to look up, nothing to do, a failed build and the next try.
- After the fixes above, all 5,306 mob / item counts and all 250 disenchanted items are the same as in `loot.json`.

## 2026-12-30: Addon 0.8.0, the account's transmog looks
- Lokiy asked for a page with the looks they have and miss. A chat line run on two characters showed how: both read the
  same 1,625 collected looks, and the game's own list has 4,196 looks for a Priest and 4,463 for a Paladin.
- `addon/LootTrackerForever/` 0.8.0: new `looks` table, once per account (FORMAT.md, "Looks"). The per-character
  `transmog` counts stay; those only count what the character's class can use.
- `server/looks.py` reads and writes the ID lists; `server/validate.py` accepts `looks` (optional, so older files still
  pass) and refuses impossible IDs. Live before the addon is given out.
- Tests: harness `looks` (steps, combat, one look learned, a failed or empty scan, two classes, a new game version),
  six refusals in `test_flow.py`.

## 2026-12-30: Addon 0.8.1, the game's list of looks is read too
- 0.8.0's first upload had all 1,625 collected looks but no list. The addon asked `TransmogUtil.GetTransmogLocation` for
  a slot, got nil, and took that for "can't read". The chat line that worked had passed the same nil: its third
  argument was 0, which Lua counts as true ("secondary slot"), and there is none for the head. The argument is optional
  in Forever (Blizzard's own interface code for 1.60.1.71619), so 0.8.1 leaves it out.
- The public item table lacks most items Forever added: 979 of the 1,625 collected. `server/transmog_tables.py` now takes
  every item with a look, and `server/build_transmog.py` names those from Wowhead.
- 0.8.0 and 0.8.1 installed in Lokiy's game folder and as the /admin zip (Lokiy's OK; older zips in
  `~/forever-backups/zips/`).

## 2026-12-30: The transmog page, forever.lokiy.dev/transmog/
- Lokiy asked for the transmog looks they have and miss. The page lists every look the game lists (4,452 for 1.60.1.71619)
  with the items that give it: have / missing, slot, armour type, source, required level, search; the filters are in the address.
  First real data: 1,443 of 4,456 looks (32%), from 1,632 collected items.
- `server/build_transmog.py`: a look counts as collected when any of its items is. Sources come from the game's own type
  (quest, vendor, drop, crafted), vendors from its tables (990 items), mobs and chances from Wowhead's tooltips. "Hidden Shirt"
  and the like are not looks and are left out. The per-character `transmog` counts only include what a class can use.
- Menu: a fifth entry; "Crafting & collection" is "Crafting" on phones, or the menu is wider than the screen.
- Crafting page: the Transmog tab links to the new page (Lokiy's OK), old `#transmog` links go there too, and the overview's
  number is the new page's total. `collection/build.py` no longer writes `transmog`; the addon still saves the counts.
- Tests: `server/test_build_transmog.py`. Checked in a browser at desktop width, 375 and 360 px.
- Slip: while testing, `collection/build.py --help` was run on the server; it takes any argument as its uploads folder and wrote
  an empty live `collection/data.json`. Rebuilt about 15 seconds later, the same numbers as before; nothing else was touched.

## 2026-12-30: The transmog page updates by itself
- Lokiy's OK. New last step in `server/cron.sh`: after an upload, new game tables or new Wowhead answers it runs
  `build_transmog.py`, then `wowhead_details.py` for at most 100 new items or vendors; the next run builds what they added.
  `~/forever-data/transmog/built` marks the last good build. The crontab is unchanged.
- Time limits of 60 s and 120 s, and nothing comes after it, so it can't hold up the other steps. It waits while a big lookup
  started by hand runs: both write the same cache file.
- Tried in a throwaway folder: no tables, first run, nothing new, an upload, a failed build and the next try, a big lookup running.
- After a game update `transmog_tables.py` still has to be run by hand (README).

## 2026-12-30: The page builders stop on a wrong argument
- After the `--help` slip above: `collection/build.py` and `server/build_site.py` took any argument as their input folder, found
  nothing in it and wrote an empty live file. Both now stop with a usage line and write nothing when the folder doesn't
  exist; `collection/build.py` also when an uploads folder is given without an output file. cron.sh's calls are unchanged.

## 2026-12-30: Transmog page: Horde, Alliance or both
- Lokiy's characters are Horde, so looks only the Alliance can get are left out by default; the choice is at the top of the page and in
  the address (`?side=alliance`, `?side=both`). Totals, slots and filters follow it. Collected looks always count. Looks and items of
  one side carry a mark.
- The game's public tables don't say the side. New `server/transmog_sides.py` (by hand, on the PC) takes it from two installed
  addons: QuestieDB (races of quests, who NPCs are friendly to, rewards, vendors) and Polestar_ItemDB (quests with gear); only
  those facts, credited on the page. They agree on 1,217 of 1,230 quests; for the rest the quest's races decide. PvP sets go by their rank's
  name, reputation items by their tooltip. A look is one side's only when every known source is; not known = both.
- Check with real data: none of the 1,443 collected looks came out as Alliance only.
- Tests: `server/test_build_transmog.py`.

## 2026-12-30: Transmog page: filter on who can get a look
- Lokiy asked for a Horde / Alliance filter too: "Who can get it" in the filter box (`?only=horde`, `alliance` or `both`) shows only the looks of one
  side, or those both sides can get. It searches all looks, also those the choice at the top leaves out; the totals keep following that choice.

## 2026-12-30: Transmog page: class marks
- Lokiy asked to mark what only some classes can get. An item is limited by the classes in its tooltip ("Classes: Priest") and, when quests are its only
  source, by the classes that can do one of those quests (QuestieDB and Polestar_ItemDB, `cls` in `sides.json`). A look is limited only
  when every item with a known source is. Up to four classes: "Priest only"; more: "Not Mage".
- No quest is limited only through an earlier quest in its chain (checked), so chains aren't followed.
- Tests: `server/test_build_transmog.py`.

## 2026-12-30: Transmog page: class filter
- Lokiy's yes. "Class" in the filter box: everything a class can get (`?cls=priest`: items without a class mark count for everyone), or only
  the items marked for it (`?cls=priest-only`). Armour a class can't wear is not left out: looks are learned for the whole account.

## 2026-12-30: Transmog page: all item details in, first automatic update
- The big lookup is done (3,430 items, 0 left) and the cron step ran for the first time at 19:30: 1,443 of 4,456 looks, 304 Alliance only,
  299 Horde only. One collected look now counts as Alliance only: its one item with a known name (286733, Fightin Fish) is an Alliance
  quest reward, and Lokiy has the look from an item the tables do not hold. Collected looks always show, so nothing to fix.

## 2027-01-01: Boss items handed out before the corpse was opened count as drops
- Asked and approved by Lokiy: Scholomance showed 8 class helms in 11 runs, but Darkmaster Gandling dropped one in all 11.
  The drop lists only had what was still in the corpse when the uploader opened it; three helms had been handed out by
  then and were only in the loot chat ("Who got what").
- New `server/handed_out.py`, run by `build_site.py` `build()`. A chat line with no loot window for its item, right after a
  boss kill (until the corpse was opened, or 3 minutes when nobody opened it), is placed by Lokiy's rule: an opened corpse
  of that boss has held the item = the boss's; never seen in any loot window = assumed to be the boss's. Seen only from
  something else = that unit's when it's clear, otherwise the dungeon's only; two bosses fit equally = the dungeon's only.
  Assumed drops are no proof for others, and every build works it out again, so a later corpse corrects them.
- Only green and better: taken literally, the rule gave bosses the ore, hides and cloth a group member picked up just after
  the fight. Crafting materials are never assumed (skinned or disenchanted).
- A boss kill whose corpse nobody opened now counts in the mob's `kills` too, or its drops would pass 100%.
- The answer is on the event (`e["drop"]`), so `build_db.py` can use the same one. `loot.json`: a mob's drop has `assumed`
  (how many of its `times` are assumed). Encounters named after nobody (Balnazzar = Grand Crusader Dathrohan) are learned
  from two kills on; 29 of 862 have no creature yet.
- Live data: 307 items added (183 proven, 63 assumed, 61 for the dungeon only), 52 boss kills, no chance above 100%,
  Gandling 11 helms in 11 kills. Uploads and addon unchanged. New `server/test_handed_out.py`.

## 2027-01-01: Jarien and Sothos count as Stratholme (Live)
- Lokiy's rule of 2026-12-22 (after Balnazzar it's the undead side, except the tier 0.5 bosses) never worked for them: the game
  names neither the two nor their chest. What shows them is the loot chat line of the one item the chest gives (Wowhead: object
  181083; 22301, 22327, 22328, 22329, 22334), five times so far, 21 to 26 December. `side_parts()` now reads those lines
  (`TIER05_ITEMS`), and Balnazzar's own corpse (Grand Crusader Dathrohan, 10812) when it's opened after the next kill.
- A kill of the two whose drop isn't in the uploads still can't be told from trash and starts the undead side.
- `handed_out.mark()` has a new `chest` argument: these items count for the dungeon, never for a
  boss (agreed with the LootTracker chat). Without it the Band of Mending of 21 December
  (nobody in the uploads opened Balnazzar) would have been assumed his.
- Compared on all 90,225 records: 44 moved, all from Undead to Live, all within two minutes of Balnazzar; 33 of 35 instances
  the same; the five drops are in Live's drop list, without a boss; Gandling still 11 helms in 11 kills. One more of Dathrohan's Correspondence counts as his (his kill and the
  chat line are now on the same side). Tests: `server/test_sides.py`, `server/test_handed_out.py`.

## 2027-01-01: Unit pages, and handed-out boss drops in the database
- Lokiy's idea and OK: click a unit and see everything it dropped. Compared first with the Vanilla+ database's NPC pages: the same
  facts, but by NPC ID from the start (no name matching), one basis for every chance, and no vendors, quests or tactics (not in
  the uploads).
- **`/db/unit/#<NPC id>`** (`site/db/unit/`): level, type and rank, kills, times looted, money, places, the boss fight's record, every
  drop with its chance, and the latest 60 drops with who got them. Chances from fewer than 10 kills are grey, with a note; a unit
  nobody looted says so instead of showing an empty list.
- **`/db/units/`** (`site/db/units/`): the searchable list: name, place or an item it dropped; filters for place, type, rank and times looted.
- Unit names in the item list and on the item pages open the unit page; Wowhead is linked from there. The loot page still links
  to Wowhead.
- `server/build_db.py`: `units()` writes `data/units.json` and `data/unit/<id % 64>.json` from the same `build_site.build()` as the loot page, in
  the existing cron step. `server/wowhead_details.py`: new kind "unit" (the tooltip's lines: level, type, rank, family); it fills the
  old "npc" names along with it, which `build_site.py` reads.
- `collect()` reads `e["drop"]` (`handed_out.py`): an item a boss handed out before its corpse was opened is that boss's drop, no longer group
  loot. Assumed ones say so, on the unit page and under "Seen dropping".
- Checked against `loot.json`: all 1,657 units (kills, times looted, every drop) and all 5,535 mob / item counts are the same; Darkmaster
  Gandling has 11 helms in 11 kills.

## 2027-01-01: The item database counts group copies once
- Lokiy: an item everybody in the group gets a copy of (Dathrohan's Correspondence: 4 from 2 corpses) is one drop per kill. The rule is
  the LootTracker chat's, in `handed_out.py`, and marks the extra chat lines `e["drop"]["copy"]`. `build_db.py` `collect()` keeps who got such a
  copy and adds no drop for it. Without the mark nothing changes, so it went in first. Test: `server/test_build_db.py`.
- Afterwards: `drop["inst"]` (a letter of Balnazzar's taken on the Undead side) is the place shown for that drop.

## 2027-01-01: A quest item everybody gets a copy of is one drop
- Asked by Lokiy: Dathrohan's Correspondence showed 4 from 2 corpses. Each group member gets their own copy, and since the
  handed-out items count, every player's chat line was added up. One kill is now one drop.
- The rule is general (`handed_out.py` `mark_copies`, `build_site.py` `personal`): the item's Wowhead tooltip has a quest line
  ("Quest Item" / "This Item Begins a Quest") and a plain "Unique", so a player can hold only one. Two of an item that go to
  two players stay two drops (gear, stacks, "Unique (6)"). An item without a looked-up tooltip waits for it.
- The extra chat lines get `copy` in `e["drop"]`, with the drop they are a copy of: any quality, up to 10 minutes after.
  "Who got what" still lists everyone. `build_db.py` skips them too (1a13d9c).
- Changed: Dathrohan's Correspondence 4 -> 2, Ysera's Tear 7 -> 2, Freya's Sigil 9 -> 2, Mark of Xavius 8 -> 3, Nefarion's
  Remit 9 -> 5. Drop chances, kills and everything else are the same; Gandling 11 helms in 11 kills.
- Bosses now always have their name in the run lists (the loot window gives none).
- Also counted now: a copy someone took after the corpse was opened, when the uploader's window had none (they already had
  theirs), up to 10 minutes after the kill. Found while comparing with /db: Dathrohan's Correspondence is 3 drops in 11
  kills (the third taken 2.5 minutes after the kill, with the group already on the Undead side: `e["drop"]["inst"]` is the
  boss's side, the line stays where it was), Heated Ancient Blade from Onyxia 2.

## 2027-01-01: Mob names on the loot page open their unit page
- Approved by Lokiy. Every mob name on the loot page (all tabs) links to `/db/unit/#<id>` instead of Wowhead; a mob without a
  unit page still goes to Wowhead (none today: all 1,657 have one). Wowhead's hover box stays (`data-wowhead`), and it still
  fills in the 543 names the addon doesn't know. Clicking elsewhere on a mob's row still opens its drops.
- `site/index.html` `npc()`. Old page in `~/forever-backups/pages-2027-01-01/`.

## 2027-01-01: The search finds everything: units, bosses, dungeons, raids, zones, objects
- Lokiy: "In the database search function, can we please also search dungeons, instances, mobs, anything?" The search box on top of every
  page (`site/shared/site.js` `find()`) now shows all of them, each marked with its kind and place: every word, any order, `'` and `()` ignored,
  or an item / NPC ID. Best match first, a few of each kind. It reads `/db/data/search.json` (20 KB) when it is first used; without that file it
  still finds items. `Site.search()` is unchanged (items only). On `/db/` the name filter shows matching units and places as links above the items.
- New `/db/place/#<name>`: a dungeon or raid with its bosses (won, lost, fastest), drops and units, the same numbers and the same
  Live / Undead split as the loot page (`places.json` is made from `build_site`'s instances); a zone with its drops and units. Without a name: the list.
  Raid = its difficulty is for more than 5 players. Unit pages link their places there.
- A boss fought under another name than its unit's: "Kirtonos" links to Kirtonos the Herald when one name starts with the other; the rest
  (Balnazzar, council fights) are found by name and open their dungeon.
- Checked: all 34 dungeons and raids equal the loot page; `server/test_build_db.py` has the places and the search.

## 2027-01-01: Short names in the search (UBRS, Strat, DM west)
- Lokiy: "yes add the short names/abbreviations". All of them are in one file, `site/shared/short-names.json`: the full name of a place or boss, then its
  short names. A word with `+` only counts next to another word that fits, so "dm west" finds Dire Maul and "west" alone doesn't. Places that
  aren't in the uploads yet (Molten Core, Blackwing Lair, Zul'Gurub, AQ, Naxxramas) are in the list and work once their first upload is in.
- A short name fits two places: both are shown (DM: Deadmines and Dire Maul). An exact short name comes first; the start of one (3 letters or more) fits too.
- The name filters on `/db/` and `/db/units/` know them as well (`Site.shortPlaces()`, complete short names only: "cross" is a crossbow, not the Crossroads).
- The server's newer dungeons had no short names to go by, so theirs are initials (ROL, COD, BMH, TDC). Test: `server/test_short_names.py`.

## 2027-01-01: The loot page's filter knows short names (UBRS, Strat, Scholo)
- Approved by Lokiy. A short name from `site/shared/short-names.json` counts as the place's full name on the Instances, Zones
  and Gathering tabs (`Site.shortPlaces`, the same as the search and /db). On Instances the place meant comes first: "sm" is
  also in many item names. `#instances:ubrs` works too.
- `site/index.html` `loadShorts()`: the list loads with the page. Loaded on first use, it got stuck behind the Instances tab's
  many Wowhead requests (names and icons); a failed load is tried again on the next use.
- Tested in a browser on the live data. Old page in `~/forever-backups/pages-2027-01-01/`.

## 2027-01-02: The crafting page takes recipes, levels and cooldowns from LootTracker Forever
- Lokiy has Tradebook switched off and said yes to using LootTracker Forever's data. The addon has saved each profession's
  learned recipes and level since 0.6.0, and every craft; the page only used the count. `collection/build.py` now merges
  them with TSM and the old Tradebook uploads: no known recipe disappears, the highest level counts. Nothing new in the addon.
- Every approved upload is read, not only the newest, so a new recipe keeps the day it was first seen. Reading one takes
  about a second, so each file's answer is kept in `~/forever-collection-data/addon-professions.json`.
- Dixie is on the page: characters only the addon has are included.
- Cooldowns: the last recorded craft + the cooldown's length. Fixes Mooncloth showing 11 February 2027: Tradebook sometimes
  saves a time 2^32 milliseconds (49.7 days) late; those are corrected too.
- Tests: new `server/test_professions.py`; `server/test_flow.py` extended.

## 2027-01-02: Auction House prices from TradeSkillMaster's public files instead of CraftProfit uploads
- Lokiy's yes, including the new step in the scheduled job. `craft/tsm_prices.py` fetches TSM's free files for EU Normal Horde
  and the whole EU by itself: no scan, no upload. 857 of the 1,057 recipe items that vendors don't sell have a price from
  Lokiy's own Auction House (CraftProfit: 611). CraftProfit uploads still work, as a backup.
- It runs at the end of `server/cron.sh`, asks at most once an hour and downloads only what changed. A failed or odd download
  keeps the last good prices and doesn't hold up the job.
- Crafting, item and loot pages use them through `Site.market()`. New there: how many of an item sell per day across the EU
  and how many of its auctions sell. Run values count loot that sells in fewer than 1 in 10 auctions at its vendor price,
  unless Lokiy sold one in the last 30 days (agreed with the LootTracker chat).
- A typed price stays until its field is emptied; before, any newer upload replaced it.
- TSM's terms ask for a credit with a link where prices show, and no bulk copies: still signed in only, never in a public file.
- `craft/server.py` changed: forever-craft restarted the same day (Lokiy's OK); the live pages checked signed in.
- Tests: new `craft/test_tsm_prices.py`.

## 2027-01-02: No more CraftProfit and Tradebook uploads
- Lokiy uses neither addon any more. The upload page no longer lists them; choosing such a file says it's no longer needed, and
  the crafting service refuses it too. Nothing was deleted: old uploads, recipes, dates and prices stay in use.
- CraftProfit was the backup for prices: if TradeSkillMaster's files ever stop, the last good prices stay (up to 30 days).
- The reading code stays in git, switched off (`RETIRED` in `craft/server.py`). Tests: new `craft/test_retired.py`.

## 2027-01-02: No more Wowhead Looter uploads
- Lokiy doesn't need them. Measured first: a build without the three approved files gives the same loot.json, and Lokiy's is the
  only upload code. The page and `validate.py` refuse them with a message; nothing was deleted, the converter stays in git.
- Combat logs stayed until the next entry: they are the only source for dungeon mobs nobody looted (1,884 deaths, five dungeons).

## 2027-01-02: No more combat log uploads
- Lokiy's yes, knowing what it costs: new dungeon and raid runs count only looted mobs (so since 29 November, the last log).
- Only the upload page changed. The six approved logs and their kill counts stay, and so does all the code (`combatlog.js`,
  `validate.py`, `match_deaths`). To bring it back: the page before this commit.

## 2027-01-02: Darkspear Islands is a battleground
- Lokiy: off the instance list, "because it's a PvP and not dungeon". It was listed because battlegrounds are left out by
  instance ID and `BATTLEGROUNDS` had only the three old ones. Forever's own is 2997: groups of 15, no bosses, and a "Medal
  awarded for fighting in Darkspear Islands" (274895).
- `server/build_site.py` `BATTLEGROUNDS` and `site/upload/combatlog.js` have it now. The uploads keep everything. No tab of
  its own: no mob or chest there gave an item.
- Gone from the loot page: 11 "runs", 30s 91c, the medal under Crafting. No other instance, mob, item or drop changed. From /db:
  its medal, Lesser Eternal Essence and Golden Pearl (only ever seen there), and its rows on Zesty Clam Meat, Dream Dust and
  Widow Blade.
- Checked the other 29 places by instance ID: all have boss fights, so none of them is PvP.
- `server/test_flow.py`: loot there, which must not show up (fails without the fix). Old files in
  `~/forever-backups/pages-2027-01-02/`.

## 2027-01-02: Darkspear Islands' loot stays
- The entry above took too much: Lokiy only asked for the instance list. `BATTLEGROUND_LOOT = {2997}` in
  `server/build_site.py`: loot there counts again, as in an open-world place (no instance, no runs, no run value). Widow
  Blade, Golden Pearl, Lesser Eternal Essence, Dream Dust and Zesty Clam Meat are back in the drop feed and /db, with the
  same counts as before. Still gone: the 11 "runs" and the medal (274895). /db shows it as a zone (`/db/place/`).
- It's 8 loot lines, all other players'; most look like clams opened or items disenchanted.
- **Found:** Alterac Valley has real loot since the 2026-12-14 uploads: 1,228 loot lines, 65 items, 20 mobs the uploader
  looted. Still left out with the other battlegrounds; that was decided on 2026-11-22, when none had loot. Lokiy's rule
  then: a Battlegrounds tab if they have loot. Asked (TODO 8.9).
- `server/test_flow.py`: a drop there counts and isn't in an instance; one in Warsong Gulch stays out.
