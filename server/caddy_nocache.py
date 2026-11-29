"""Adds the no-cache header to the forever.lokiy.dev block of the live Caddyfile (after `import hardening`). Prints
nothing secret. Safe to run twice.   python3 caddy_nocache.py /etc/caddy/Caddyfile"""
import sys

path = sys.argv[1]
text = open(path, encoding="utf-8").read()
start = text.index("\nforever.lokiy.dev {")
end = text.index("\n}", start)
block = text[start:end]
if 'header ?Cache-Control "no-cache"' in block:
    print("already there")
    sys.exit(0)
anchor = "\n    import hardening\n"
assert block.count(anchor) == 1, "import hardening not found once in the forever block"
new = block.replace(anchor, anchor + "    # pages are checked for a new version on every visit (the upload service sets its own header)\n"
                    '    header ?Cache-Control "no-cache"\n')
open(path, "w", encoding="utf-8").write(text[:start] + new + text[end:])
print("added")
