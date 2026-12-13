# craft/

The crafting calculator's service: the recipe database, Lokiy's TSM data and CraftProfit's auction prices, for forever.lokiy.dev/craft/
(the page is `site/craft/index.html`).

| | |
|---|---|
| Service | `server.py`, systemd `forever-craft`, port 8768 (localhost only) |
| Data | `~/forever-craft-data/craft.db` (SQLite) and `uploads/` (every TSM file, gzipped, never deleted) |
| Caddy | `/craft/api/*` → 8768; `/craft/api/tsm*` behind the admin password |
| Install | once: `sudo bash ~/forever/craft/install.sh` (service + Caddy routes) |
| Tests | `python3 craft/test_craft.py` (throwaway folder, port 8798, made-up TSM file) |
| Backups | `server/cron.sh`: `~/forever-backups/craft-<date>.tar.gz` daily, last 14 kept |

## Recipes

`recipes.py` is the source: items (with vendor prices and the 22 Nov AH snapshot) and recipes (spell, reagents,
items per craft, where the data comes from). The service refills the recipe tables from it whenever the file changes,
so editing it needs no restart. Wowhead Forever is leading unless Lokiy says otherwise; when an upload's TSM recipes
(what the game told TSM) differ from the database, the upload answer says so.

## Recipe database (all recipes)

`catalog.json` holds every Tailoring, Enchanting and Alchemy recipe in WoW Forever (835, from Wowhead Forever;
alchemy refreshed 2026-12-13, the others 2026-11-25): spell,
product and how many a craft makes, reagents and amounts, skill to learn and when it turns grey, where it's learned,
plus each item's name, quality and Wowhead's average AH price. The service copies it into the `catalog*` tables
whenever the file changes (no restart) and serves it at `GET /craft/api/catalog` (public) with the vendor prices TSM
knows. The page's "All recipes" tab shows it with cost, price and profit. To refresh it, follow the steps at the top
of `import_wowhead.py` (Wowhead refuses scripts, so the lists are saved from a browser); `--merge` refreshes only
the professions given. TSM uploads are checked
against it too: a recipe where the game says something else is reported in the upload answer.

## Saved page state

Once a browser has signed in, the page keeps its prices, price history, batches and sales on the server
(`GET/POST /craft/api/tsm/state`, behind the admin password): one JSON document in the `state` table with a version
number. A save based on an older version is refused with the current one; the page merges (newest price per item,
batches and sales by id, history by entry) and saves again, so two computers don't overwrite each other.

## TSM uploads

`POST /craft/api/tsm/upload` with `TradeSkillMaster.lua` from
`World of Warcraft\_forever_\WTF\Account\<account>\SavedVariables\`. `tsm.py` reads it as data (via
`server/luadata.py`) and takes TSM's accounting (sales, purchases, cancelled, expired, postage, other income), the
characters' gold and TSM's recipe list. Each ledger row is stored once with the most times it was in a single file,
so uploads from several computers combine without double counting. `GET /craft/api/tsm` returns it all for the
page's TSM tab.

## CraftProfit uploads (auction prices)

`POST /craft/api/tsm/craftprofit` with `CraftProfit.lua` from the same SavedVariables folder: the save file of the
third-party addon CraftProfit (Vystery), whose AH scan sees every listing. `craftprofit.py` reads it as data and
takes **only prices** from the Auction House scanned last (`realms["Normal-Horde"]`): per item its market value
(cheapest 20% of listings), unless that is more than a day older than its lowest buyout (CraftProfit refreshes market
values only in its depth scan), else the lowest buyout; each with its scan time. A price replaces the stored one only
when it is at least as new (`cp_prices`); uploads are listed in `cp_uploads` and kept gzipped in `uploads/`.
Its `learned` list (each character's recipes) goes to the `known` table by first name, together with TSM's
`players` per recipe; `GET /craft/api/tsm` returns them as `known` = {spell: [names]}, shown on the page as who
knows a recipe. The shopping list and settings in the file are never stored or sent to the page.
`GET /craft/api/tsm` returns the prices under `craftprofit`. The page puts them after vendor and your own prices and
before TSM and Wowhead, labelled "AH <age>", and an upload sets a calculator price when it is newer (price history).

CraftProfit writes the file packed (base 36, `packed = 2`, see `craftprofit.py`). A CraftProfit update can change
that: a newer `packed` version or more than 2% entries in an unknown form refuse the upload with a message, and
nothing is stored. Then update `craftprofit.py` from CraftProfit's `Core.lua` (`PackDB` / `UnpackDB`).

A code change to `server.py`, `tsm.py` or `craftprofit.py` needs a restart: `sudo systemctl restart forever-craft`,
or without sudo kill the service's main PID (it runs as lokiy with `Restart=always`, so systemd starts it again).
