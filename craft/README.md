# craft/

The crafting calculator's service: the recipe database, Lokiy's TSM data, known recipes (Tradebook)
and CraftProfit's auction prices, for forever.lokiy.dev/crafting/ (`site/crafting/index.html`;
the older /craft/ redirects there, the API stays at /craft/api/). All files are uploaded on /upload/ (`site/upload/index.html`).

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

`catalog.json` holds every Tailoring, Enchanting, Alchemy, Cooking, First Aid and Fishing recipe in WoW Forever (983):
spell, product and how many a craft makes, reagents, skill to learn and when it turns grey, where it's learned
(`source`: Wowhead's kinds; `where`: names, zones, chances), plus each item's name, quality and Wowhead's average AH
price, and `vendor`: reagents vendors sell without a limit. The service copies it into the `catalog*` tables whenever
the file changes (no restart) and serves it at `GET /craft/api/catalog` (public), TSM's own vendor prices over the
file's. TSM uploads are checked against it: a recipe where the game says something else is reported in the answer.

To refresh it (after a patch, or when an upload reports differences), in this order:
1. Only for new recipes or Wowhead's average prices: the steps at the top of `import_wowhead.py` (Wowhead refuses
   scripts, so the lists are saved from a browser). It knows three professions and drops the rest.
2. `import_tradebook.py`, on the PC with the game, after opening every profession's window with the addon Tradebook:
   the game's own reagents and amounts, the other professions, skill levels and where to learn. It leaves out Season
   of Discovery's recipes (Tradebook marks them), which aren't in Forever. Then check `recipes.py` (the calculator).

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

## Auction House prices (TSM's public files)

Since 2027-01-02 the server fetches them itself: `tsm_prices.py`, run by `server/cron.sh`, reads TradeSkillMaster's free
public files (https://tradeskillmaster.com/public-data) for EU Normal Horde (market value, lowest buyout) and for the whole EU
(market value, sale rate, sold per day) into `DATA/tsm-prices.json`. It asks at most once an hour and downloads only what
changed (ETag). A download that fails or looks wrong (columns, item count, time, prices all several times up or down) changes
nothing: the last good prices stay. What happened is one line in `~/forever-data/build.log`. By hand:
`python3 craft/tsm_prices.py --now`. Tests: `test_tsm_prices.py`.

TSM's terms: credit "Pricing data from TradeSkillMaster" with a link where the prices show; never republish them in bulk. So
they go out only signed in (`GET /craft/api/tsm`, `tsmPrices`), and never into a file in the web root.

`Site.market()` (`site/shared/site.js`) picks an item's price for the crafting, loot and item pages: TSM's market value; for an
item TSM has none for, or when TSM's files are over a day older than a CraftProfit scan, CraftProfit's. Nothing over 30 days
old. A price typed on the crafting page comes first until its field is emptied; uploads no longer replace a typed price.

## Uploads the site no longer takes: CraftProfit and Tradebook

Lokiy uses neither addon any more (2027-01-02): the upload page doesn't list them, and the page and the service (`RETIRED` in
`server.py`, answer 410) refuse their files with a message. What they brought in stays: the kept uploads, recipes and dates,
and CraftProfit's prices for the few items TSM has none for, until those are 30 days old. The code that reads them stays too;
`FOREVER_CRAFT_OLD_UPLOADS=1` in the service's environment takes the files again (the upload page's `KINDS` needs its routes back).

## CraftProfit uploads (not taken any more)

`POST /craft/api/tsm/craftprofit` with `CraftProfit.lua` from the same SavedVariables folder: the save file of the
third-party addon CraftProfit (Vystery), whose AH scan sees every listing. `craftprofit.py` reads it as data and
takes **only prices** from the Auction House scanned last (`realms["Normal-Horde"]`): per item its market value
(cheapest 20% of listings), unless that is more than a day older than its lowest buyout (CraftProfit refreshes market
values only in its depth scan), else the lowest buyout; each with its scan time. A price replaces the stored one only
when it is at least as new (`cp_prices`); uploads are listed in `cp_uploads` and kept gzipped in `uploads/`.
Its `learned` list isn't used: it also has recipes the character doesn't know (178 of Lokiy's 558 on 2026-12-22,
against Tradebook's list). The shopping list and settings in the file are never stored or sent to the page.
`GET /craft/api/tsm` returns the prices under `craftprofit`. The pages use them where TSM's public
files have no price (above), and an upload sets a saved calculator price when it is newer (price history).

CraftProfit writes the file packed (base 36, `packed = 2`, see `craftprofit.py`). A CraftProfit update can change
that: a newer `packed` version or more than 2% entries in an unknown form refuse the upload with a message, and
nothing is stored. Then update `craftprofit.py` from CraftProfit's `Core.lua` (`PackDB` / `UnpackDB`).

## Tradebook uploads (not taken any more)

`POST /craft/api/tsm/tradebook` with `Tradebook.lua` from the same SavedVariables folder: the save file of the
third-party addon Tradebook (tradebook.cc, MIT). `tradebook.py` takes each character's professions, levels, learned
recipes and running cooldowns, nothing else. Tradebook saves a recipe under a character only when the game says it is
learned, so it is the leading source; it updates when the profession's window is opened. The spells go to the `known`
table by first name, together with TSM's `players`; `GET /craft/api/tsm` returns them as `known` = {spell: [names]}.
The file is kept gzipped in `uploads/tradebook-*`, where `collection/build.py` reads levels, recipes and cooldowns for
the public `data.json`. A save file of another version than 5 is refused until the reader is updated.

A code change to `server.py`, `tsm.py`, `tsm_prices.py`, `craftprofit.py` or `tradebook.py` needs a restart: `sudo systemctl restart forever-craft`,
or without sudo kill the service's main PID (it runs as lokiy with `Restart=always`, so systemd starts it again).
