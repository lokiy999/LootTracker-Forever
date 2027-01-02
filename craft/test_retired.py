#!/usr/bin/env python3
"""The service as it runs on the server: CraftProfit and Tradebook files are refused, whatever is in them and however big,
and nothing is stored; prices they brought in earlier are still handed out. test_craft.py tests the rest.

    python3 test_retired.py
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8797


def call(path, body=None, headers=None):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=body, headers=headers or {}, method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


with tempfile.TemporaryDirectory() as data:
    env = {k: v for k, v in os.environ.items() if k != "FOREVER_CRAFT_OLD_UPLOADS"}
    proc = subprocess.Popen([sys.executable, os.path.join(HERE, "server.py")], stderr=subprocess.DEVNULL,
                            env={**env, "FOREVER_CRAFT_DATA": data, "FOREVER_CRAFT_PORT": str(PORT)})
    try:
        for _ in range(50):
            try:
                call("/craft/api/recipes")
                break
            except OSError:
                time.sleep(0.2)
        now = int(time.time())
        con = sqlite3.connect(os.path.join(data, "craft.db"))
        with con:  # an upload from before
            con.execute("INSERT INTO cp_prices VALUES ('Normal-Horde', 4338, 480, 'min', 90, ?)", (now,))
            con.execute("INSERT INTO cp_uploads (at, size, file, market, last_scan, saved_at, items, updated) "
                        "VALUES (?, 1, 'craftprofit-x.lua.gz', 'Normal-Horde', ?, ?, 1, 1)", (now, now, now))
        con.close()
        for route, body, says in (("craftprofit", b"CraftProfitDB = { }", "TradeSkillMaster by itself"), ("tradebook", b"TradebookDB = { }", "LootTracker Forever")):
            for b in (body, body + b" " * 20 * 1024 * 1024):
                status, err = call(f"/craft/api/tsm/{route}", b)
                assert status == 410 and "no longer needed" in err["error"] and says in err["error"], (route, status, err)
            status, err = call(f"/craft/api/tsm/{route}", body, {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"})
            assert status == 403, (status, err)
        assert os.listdir(os.path.join(data, "uploads")) == []
        status, t = call("/craft/api/tsm")
        assert t["craftprofit"]["prices"] == {"4338": [480, "min", 90, now]} and len(t["craftprofit"]["uploads"]) == 1 and t["tradebook"] == [], t["craftprofit"]
        # TradeSkillMaster's upload is as before: it still reads the file
        status, err = call("/craft/api/tsm/upload", b"Foo = { }")
        assert status == 400 and "TradeSkillMaster" in err["error"], err
        print("ok: CraftProfit and Tradebook refused, nothing stored, earlier prices still there, TSM's upload still reads")
    finally:
        proc.terminate()
        proc.wait()
