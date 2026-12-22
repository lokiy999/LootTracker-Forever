#!/usr/bin/env python3
"""Test of item_index.py with made-up data and no network.   python3 server/test_item_index.py"""
import json
import os
import tempfile

import item_index


def main():
    with tempfile.TemporaryDirectory() as tmp:
        web, data, coll = (os.path.join(tmp, d) for d in ("web", "data", "coll"))
        for d in (os.path.join(web, "collection"), data, coll):
            os.makedirs(d)
        item_index.CATALOG = os.path.join(tmp, "catalog.json")
        loot = {"items": [{"id": 1, "q": 4}, {"id": 2, "q": 3}, {"id": 3}], "mobs": [{"drops": [{"id": 4, "q": 2}]}],
                "gathering": [{"source": {"kind": "items"}, "items": [{"id": 5, "q": 1}], "from": [{"id": 6, "got": [{"id": 5, "q": 1}]}, {"id": 0, "got": []}]}],
                "instances": [{"drops": [], "runList": [{"got": [{"id": 7, "q": None}], "items": []}]}], "players": [{"made": [{"id": 8, "q": 1}]}]}
        for path, content in ((os.path.join(web, "loot.json"), loot),
                              (item_index.CATALOG, {"items": {"10": ["Bolt", 1, None, 1]}, "recipes": [{"item": 10}, {"item": None}]}),
                              (os.path.join(web, "collection", "data.json"), {"items": [{"id": 20}], "addon": {"characters": [{"worn": [{"id": 21}]}]}}),
                              # 99 is an item only the private data has: it must not get into the public index
                              (os.path.join(coll, "items.json"), {"20": {"name": "Lei", "quality": 4}, "99": {"name": "Private", "quality": 1}})):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(content, f)
        asked = []

        def fetch(i):
            asked.append(i)
            if i == 3:
                return None  # Wowhead doesn't know it
            if i == 4:
                raise OSError("no answer")
            return [f"Item {i}", None if i == 2 else 1, i * 10]

        def read():
            with open(os.path.join(web, "items.json"), encoding="utf-8") as f:
                return json.load(f)["items"]
        item_index.build(3, web, data, coll, fetch, 0)
        assert asked == [1, 2, 3], asked
        assert read() == {"1": ["Item 1", 1, 10], "2": ["Item 2", 3, 20], "10": ["Bolt", 1], "20": ["Lei", 4]}, read()  # 2: the upload's quality
        item_index.build(100, web, data, coll, fetch, 0)
        assert asked[3:] == [4, 5, 6, 7, 8, 21, 10, 20], asked  # items with a name already come last, only for their price
        assert set(read()) == {"1", "2", "5", "6", "7", "8", "10", "20", "21"} and read()["10"] == ["Bolt", 1, 100], read()
        item_index.build(100, web, data, coll, fetch, 0)
        assert asked[11:] == [4], asked  # only the one that failed
    tip = '<div class="whtt-sellprice">Sell Price: <span class="moneygold">1</span> <span class="moneysilver">94</span> <span class="moneycopper">7</span></div><span class="moneycopper">9</span>'
    assert item_index.sell_price(tip) == 19407 and item_index.sell_price("<b>Quest Item</b>") == 0
    print("ok: item index")


if __name__ == "__main__":
    main()
