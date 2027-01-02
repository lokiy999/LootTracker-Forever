# Minor changes

## 2026-11-06

- Upload service installed by Lokiy and running (port 8767). The upload and admin pages are not deployed yet.

## 2026-11-22

- Upload page: "Upload another file" and "Back" led to `/loot/upload/` and `/loot/` (V+ paths left from the copy), now
  `/upload/` and `/`; the admin page's code links are `/upload/#code=…`. Deployed; old pages in
  `~/forever-backups/pages-2026-11-22/`.
- Line endings of six files back to LF: copies from the PC (git `core.autocrlf`) had made them CRLF on 11-22.

## 2026-11-23

- Admin page links to the open items page (`/admin/todo/`, made by the Forever hub's `tools/todo.py`). Deployed; old
  page in `~/forever-backups/pages-2026-11-23/admin/`.

## 2026-11-29

- Upload page: the box after an upload showed "undefined" for Mobs, Drops and Runs (field names left from the V+ page).
  It now shows what `validate.py`'s summary has: Kills, Corpses looted, Items looted, Boss fights, Events, Dates.
  Deployed; old page in `~/forever-backups/pages-2026-11-29/upload/`.
- Lokiy's browser showed the old upload page after the combat log change (Caddy sends no cache rule for
  forever.lokiy.dev). `server/caddy_nocache.sh` + `.py` add `header ?Cache-Control "no-cache"` like the lokiy.dev
  sites; waiting on Lokiy's sudo (TODO 7.7). `server/forever.caddy` now matches the live block (`import hardening`).
- Old page backups in `/var/www/forever` (22 `*.bak*` files: main page, upload, craft, collection, admin zip):
  Lokiy wants them inaccessible, not moved. Already so: the block's `import hardening` answers 404 for `*.bak*`
  (checked one per folder; admin ones are 401 without the password). No Caddy change needed.

## 2026-12-19
- Instances tab: "Latest run" is the default sort, first in the row (Lokiy).

## 2026-12-30
- Overview: "disenchanted into" no longer shows in New epics, until further notice (Lokiy). Recent drops and Who got what keep it.

## 2027-01-02
- forever-craft restarted (Lokiy's OK): the server itself now refuses CraftProfit and Tradebook files (410). Prices and TSM uploads checked.
