#!/bin/bash
# Makes browsers check forever.lokiy.dev's pages for a new version on every visit (Lokiy, 2026-11-29: an old upload
# page stayed in the browser after a change). Adds `header ?Cache-Control "no-cache"` to the forever.lokiy.dev block,
# like the lokiy.dev sites have. Run once with sudo: sudo bash ~/forever/server/caddy_nocache.sh
# Backs the Caddyfile up first and puts it back if the new config doesn't validate. Safe to run twice.
set -e
CF=/etc/caddy/Caddyfile
BAK="$CF.bak-$(date +%F-%H%M%S)"
cp -p "$CF" "$BAK"
python3 /home/lokiy/forever/server/caddy_nocache.py "$CF"
if ! caddy validate --adapter caddyfile --config "$CF"; then
	cp -p "$BAK" "$CF"
	echo "config didn't validate: $CF put back, nothing changed"
	exit 1
fi
systemctl reload caddy
echo "done (backup: $BAK)"
