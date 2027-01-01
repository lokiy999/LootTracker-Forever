"""Checks site/shared/short-names.json, the search box's short names: {full name: "short names, separated by spaces"}."""
import json
import os
import re

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "shared", "short-names.json"), encoding="utf-8") as f:
    pairs = json.load(f, object_pairs_hook=list)
names = [n for n, _ in pairs]
assert len(names) == len(set(names)), "a name is in there twice"
for name, short in pairs:
    words = short.split(" ")
    assert all(re.fullmatch(r"\+?[a-z0-9]+", w) for w in words) and len(words) == len(set(words)) and words[0][0] != "+", (name, short)
short = {n: s.split(" ") for n, s in pairs}
assert {n for n, s in short.items() if "dm" in s} == {"Dire Maul", "Deadmines", "The Deadmines"} and "ubrs" in short["Upper Blackrock Spire"]
print("ok: short names")
