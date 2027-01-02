#!/bin/bash
# Rebuilds forever.lokiy.dev after an approval (TODO 5.7) and keeps a daily backup of the uploads (5.8) and of the
# crafting service's data (craft/). Separate from
# V+'s sync_db.sh. Runs from the lokiy user's crontab:
#   */5 * * * * /home/lokiy/forever/server/cron.sh
DATA=/home/lokiy/forever-data
BACKUPS=/home/lokiy/forever-backups
LOG=$DATA/build.log

exec 8>/tmp/forever-cron.lock
flock -n 8 || exit 0

if [ -e "$DATA/rebuild-requested" ] && [ "$DATA/rebuild-requested" -nt /var/www/forever/loot.json ]; then
	python3 /home/lokiy/forever/server/build_site.py "$DATA" /var/www/forever/loot.json >>"$LOG" 2>&1 ||
		echo "$(date -u '+%F %T') build failed" >>"$LOG"
	# Items only other players got have no quality in the uploads: look new ones up at Wowhead (at most 200 a time),
	# and rebuild once if any were, so the quality filters place them (Lokiy, 2026-12-19)
	Q=$(python3 /home/lokiy/forever/server/item_quality.py "$DATA" /var/www/forever/loot.json 200 2>>"$LOG" | tail -n 1)
	echo "$(date -u '+%F %T') $Q" >>"$LOG"
	case "$Q" in
	"looked up 0;"*|"") ;;
	*) python3 /home/lokiy/forever/server/build_site.py "$DATA" /var/www/forever/loot.json >>"$LOG" 2>&1 ||
		echo "$(date -u '+%F %T') build failed" >>"$LOG" ;;
	esac
fi

# Uploads are never deleted, so one archive a day of everything; the last 14 stay
TODAY=$BACKUPS/forever-$(date -u +%F).tar.gz
if [ ! -e "$TODAY" ]; then
	mkdir -p "$BACKUPS"
	# Only what exists yet: tar fails on a missing folder, which would skip the backup until every one of these exists
	PARTS=$(cd "$DATA" 2>/dev/null && ls -d approved rejected wowhead-raw codes.json log.jsonl 2>/dev/null)
	[ -n "$PARTS" ] && tar -czf "$TODAY.part" -C "$DATA" $PARTS 2>/dev/null && mv "$TODAY.part" "$TODAY"
	ls -1t "$BACKUPS"/forever-*.tar.gz | tail -n +15 | xargs -r rm -f
fi

# The crafting service's data (craft/): a consistent copy of the database plus every TSM upload; the last 14 stay
CRAFT=/home/lokiy/forever-craft-data
CTODAY=$BACKUPS/craft-$(date -u +%F).tar.gz
if [ -e "$CRAFT/craft.db" ] && [ ! -e "$CTODAY" ]; then
	mkdir -p "$BACKUPS"
	TMPD=$(mktemp -d)
	python3 -c 'import sqlite3, sys; sqlite3.connect(sys.argv[1]).backup(sqlite3.connect(sys.argv[2]))' "$CRAFT/craft.db" "$TMPD/craft.db" &&
		tar -czf "$CTODAY.part" -C "$TMPD" craft.db -C "$CRAFT" uploads 2>/dev/null && mv "$CTODAY.part" "$CTODAY"
	rm -rf "$TMPD"
	ls -1t "$BACKUPS"/craft-*.tar.gz | tail -n +15 | xargs -r rm -f
fi

# The collection page (collection/): rebuilt when a TSM upload, an approved LootTracker Forever upload (its collection
# snapshot) or the builder is newer than its data, and hourly so items Wowhead didn't answer for are tried again
COLL=/var/www/forever/collection/data.json
if [ -d "$CRAFT/uploads" ] && { [ ! -e "$COLL" ] || [ -n "$(find "$CRAFT/uploads" "$DATA/approved" /home/lokiy/forever/collection/build.py -newer "$COLL" -print -quit 2>/dev/null)" ] ||
	[ -n "$(find "$COLL" -mmin +60)" ]; }; then
	python3 /home/lokiy/forever/collection/build.py >>"$LOG" 2>&1 || echo "$(date -u '+%F %T') collection build failed" >>"$LOG"
fi

# Item names for the search box and the item pages (/items.json): after the loot, the collection or the recipes changed.
# New items are looked up at Wowhead, at most 100 a run; until all are named (or Wowhead answered no) it goes on each hour
INDEX=/var/www/forever/items.json
if [ ! -e "$INDEX" ] || [ -n "$(find /var/www/forever/loot.json "$COLL" /home/lokiy/forever/craft/catalog.json /home/lokiy/forever/server/item_index.py -newer "$INDEX" -print -quit 2>/dev/null)" ]; then
	N=$(python3 /home/lokiy/forever/server/item_index.py 100 2>>"$LOG") || N="item index failed"
	echo "$(date -u '+%F %T') $N" >>"$LOG"
fi

# The item database (/db/data/): after the loot pages or its own scripts changed, or new Wowhead tooltips came in. New
# items are looked up at most 100 a run; what they add is built in the next run, until nothing is left. Nothing important
# after it: a failure or a slow answer here can't hold up anything above (Lokiy's OK, 2026-12-30)
DB=/var/www/forever/db/data/items.json
if [ ! -e "$DB" ] || [ -n "$(find /var/www/forever/loot.json "$DATA/wowhead-details.json" /home/lokiy/forever/server/build_db.py /home/lokiy/forever/server/item_stats.py -newer "$DB" -print -quit 2>/dev/null)" ]; then
	if N=$(timeout 240 python3 /home/lokiy/forever/server/build_db.py "$DATA" 2>>"$LOG"); then
		W=$(timeout 240 python3 /home/lokiy/forever/server/wowhead_details.py 100 "$DATA" 2>>"$LOG") || W="Wowhead lookups failed"
		echo "$(date -u '+%F %T') $(echo "$N" | tail -n 1); $W" >>"$LOG"
	else
		echo "$(date -u '+%F %T') item database build failed" >>"$LOG"
	fi
fi

# The transmog page (/transmog/): after an upload, new game tables (transmog_tables.py, by hand) or new Wowhead answers.
# New items are looked up at most 100 a run; what they add is built in the next run. Not while a big lookup started by hand
# runs: both write the same file
TM=$DATA/transmog
if [ -e "$TM/tables.json" ] && ! pgrep -f "wowhead_details.py [0-9]+ $TM\$" >/dev/null && { [ ! -e "$TM/built" ] || [ -n "$(find "$DATA/approved" "$DATA/wowhead-details.json" "$TM/tables.json" "$TM/wowhead-details.json" /home/lokiy/forever/server/build_transmog.py -newer "$TM/built" -print -quit 2>/dev/null)" ]; }; then
	touch "$TM/building"
	if N=$(timeout 60 python3 /home/lokiy/forever/server/build_transmog.py "$DATA" 2>>"$LOG"); then
		mv "$TM/building" "$TM/built"
		W=$(timeout 120 python3 /home/lokiy/forever/server/wowhead_details.py 100 "$TM" 2>>"$LOG") || W="Wowhead lookups failed"
		echo "$(date -u '+%F %T') $N; $W" >>"$LOG"
	else
		echo "$(date -u '+%F %T') transmog build failed" >>"$LOG"
	fi
fi

# Auction House prices: TradeSkillMaster's free public files (craft/tsm_prices.py). It asks at most once an hour, downloads only
# what changed, and keeps the last good prices when something is wrong. Last, so a slow answer can't hold up anything above
# (Lokiy's OK, 2027-01-02)
if [ -d "$CRAFT" ]; then
	N=$(timeout 60 python3 /home/lokiy/forever/craft/tsm_prices.py 2>>"$LOG") || N="${N:-TSM prices failed}"
	[ -n "$N" ] && echo "$(date -u '+%F %T') $N" >>"$LOG"
fi
exit 0
