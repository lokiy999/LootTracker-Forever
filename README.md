# LootTracker-Forever
Loot tracking addon for WoW Forever, with an upload service and website for community drop rates and personal loot history.

Status: drafts of the addon, upload service and site, not tested in game and not deployed. The plan, in order, is [docs/TODO.md](docs/TODO.md).

## Layout

| Folder | What | Runs where |
|---|---|---|
| `addon/` | The WoW Forever addon players install | Players' game clients |
| `server/` | Upload service and the scripts that build the site data | lokiy.dev server |
| `site/` | The Forever loot website, crafting and collection (`site/crafting/`; `site/craft/` and `site/collection/` only redirect to it) | lokiy.dev server (Caddy) |
| `craft/` | Crafting calculator service: recipe database and TSM uploads | lokiy.dev server |
| `collection/` | Builds the characters and collection data (`/collection/data.json`) for `site/crafting/` from the uploads | lokiy.dev server |
| `docs/` | TODO, HISTORY, how to edit, research notes | here |

## Vanilla+ and Forever are separate

This repo is only for **WoW Forever** (Blizzard's official Classic+, modern addon API). The Vanilla+ private server
has its own projects, and nothing here should be copied back into them or the other way round without a reason:

| | Vanilla+ | WoW Forever |
|---|---|---|
| Addon | `LootTracker` repo (1.12 addon API) | `addon/` here (modern API, Midnight restrictions) |
| Uploads | `~/loot-upload` on the server | `server/` here (own port, own data folder) |
| Site | lokiy.dev/loot, item data from db.lokiy.dev | own address, item data from Wowhead |
| Sim / item database | sim.lokiy.dev, db.lokiy.dev | none (Wowhead) |

## How to edit

- On the server the repo is at `/home/lokiy/forever` (open that folder in VS Code over SSH).
- Pushing uses the deploy key `~/.ssh/github_forever` via the `github-forever` host in `~/.ssh/config`
  (remote `git@github-forever:lokiy999/LootTracker-Forever.git`). That key only works for this repo.
- Plan and open items: `docs/TODO.md`, worked top to bottom; tick items with `[x]`.
- What changed and when: add an entry at the bottom of `docs/HISTORY.md` with every change.
- Each folder's README says how that part is built and deployed once it exists.
- Tests: `python addon/test/harness.py` (needs `lupa`, run on the PC), `python3 server/test_sides.py` (runs, dungeons with parts), `python3 server/test_flow.py` (on the server, uses a throwaway folder and port 8799) and `node server/test_combatlog.js` (the upload page's combat log reader; PC or server).
- Upload service: `server/`, data in `~/forever-data`, port 8767, service `loot-upload-forever`. Site: copy `site/` to `/var/www/forever`.
- Every page loads `site/shared/site.js` (menu, item search, item links) first; item pages are `site/item/`. Their names: `python3 server/item_index.py [max lookups]` writes `/var/www/forever/items.json` (names, qualities, vendor sell prices); cron.sh runs it after the data changed.
- Item database (/db/): `python3 server/build_db.py` writes `/var/www/forever/db/data/` from the approved uploads and the Wowhead cache; `python3 server/wowhead_details.py [max lookups]` fills that cache (item and unit tooltips, object names) with what the build listed as missing, then build again. The lists are `site/db/` (items) and `site/db/units/`, a unit's page is `site/db/unit/`, the filters' stats and types come from `server/item_stats.py`, the item pages show the same data. Test: `python3 server/test_build_db.py` (server: it needs rsync).
  It also writes `places.json` (`/db/place/#<name>`: a dungeon, raid or zone) and `search.json` (what the search box on every page finds besides items).
  Short names for the search (UBRS, Strat) are in `site/shared/short-names.json`: add a line there, run `server/test_short_names.py`, copy it to `/var/www/forever/shared/`.
- Transmog page (/transmog/): `python3 server/build_transmog.py` writes `/var/www/forever/transmog/data.json` and `total.json` from the newest upload with looks (addon 0.8.0+), the game tables and Wowhead's answers. Which side can get a look comes from `~/forever-data/transmog/sides.json`: made on the PC with `python server/transmog_sides.py <AddOns folder> sides.json` (reads the installed QuestieDB and Polestar_ItemDB), copied over by hand, then build; again after a game update. After a game update also run `python3 server/transmog_tables.py <version>` (the version is in the World of Warcraft folder's `.build.info`), then build. Items to look up: `python3 server/wowhead_details.py 8000 ~/forever-data/transmog`, then build again. The page is `site/transmog/`. Test: `python3 server/test_build_transmog.py`.
- Item qualities the uploads lack (items only other players got): `python3 server/item_quality.py` fills `~/forever-data/quality.json` from Wowhead; cron.sh runs it after each rebuild and rebuilds again when it found new items.

What the game allows: `docs/FINDINGS.md`. Save format: `docs/FORMAT.md`. Wowhead Looter uploads: `docs/WOWHEAD.md`.
Tests: `addon/test/harness.py` and `replay.py` (PC, they need lupa); `python3 server/test_flow.py` (server).
