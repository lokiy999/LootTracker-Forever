#!/usr/bin/env python3
"""craft/tsm_prices.py against a made-up TSM on this computer: fetching, "nothing new", and every kind of bad file.

    python3 test_tsm_prices.py
"""
import json
import os
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SERVE, SEEN = {}, []  # file -> (code, etag, body)


class FakeTSM(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        code, etag, body = SERVE["eu" if "region" in self.path else "realm"]
        if code == 200 and self.headers.get("If-None-Match") == etag:
            code, body = 304, b""
        SEEN.append((self.path, code))
        self.send_response(code)
        self.send_header("ETag", etag)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


web = ThreadingHTTPServer(("127.0.0.1", 0), FakeTSM)
threading.Thread(target=web.serve_forever, daemon=True).start()
os.environ["FOREVER_TSM_BASE"] = f"http://127.0.0.1:{web.server_port}/forever"
import tsm_prices as tp  # noqa: E402

NOW = 1798880000  # 2027-01-02 08:53:20 UTC


def realm(n=1500, price=1000, at="2027-01-02T08:00:00Z", head="itemId,name,marketValue,minBuyout,recent,historical,updatedAt"):
    return (head + "\n" + "".join(f'{i},"Name, {i}",{price + i},{price if i % 2 else ""},1,1,{at}\n' for i in range(1, n + 1))).encode()


def region(n=1500, at="2027-01-01T01:00:00Z"):
    return ("itemId,name,marketValue,historical,avgSalePrice,saleRate,soldPerDay,updatedAt\n"
            + "".join(f"{i},N,{2000 + i},1,1,{"" if i == 2 else 0.1234},7.5,{at}\n" for i in range(1, n + 1))).encode()


with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "tsm-prices.json")
    assert tp.for_site(path) is None
    SERVE.update(realm=(200, '"r1"', realm()), eu=(200, '"e1"', region()))
    line, wrong = tp.run(path, NOW)
    assert not wrong and "realm 1500 items, 53 min old" in line and "eu 1500 items" in line, line
    d = tp.for_site(path)
    assert (d["prices"]["1"], d["prices"]["2"], d["eu"]["1"]) == ([1001, 1000], [1002, 0], [2001, 0.123, 7.5]) and d["eu"]["2"] == [2002, None, 7.5], d["eu"]["2"]
    assert d["updated"] == NOW - 3200 and len(d["prices"]) == len(d["eu"]) == 1500
    # within the hour nothing is asked; after it only "has it changed?"; --now asks at once
    SEEN.clear()
    assert tp.run(path, NOW + 300) == ("", False) and not SEEN
    assert tp.run(path, NOW + 3600) == ("", False) and [c for _, c in SEEN] == [304, 304], SEEN
    SEEN.clear()
    assert tp.run(path, NOW + 3700, force=True) == ("", False) and len(SEEN) == 2
    assert tp.for_site(path) == d
    # a new realm file, the EU one unchanged
    SERVE["realm"] = (200, '"r2"', realm(price=1100, at="2027-01-02T11:00:00Z"))
    line, wrong = tp.run(path, NOW + 4 * 3600)
    assert not wrong and "realm" in line and "eu" not in line, line
    good = tp.for_site(path)
    assert good["prices"]["1"] == [1101, 1100] and good["eu"] == d["eu"]

    # every kind of bad answer: the last good prices stay, the other file still updates, the same bad file isn't fetched twice
    later = "2027-01-02T14:00:00Z"
    bad = {
        "error page": (200, b"<html>Down for maintenance</html>", "no column"),
        "empty": (200, b"", "no column"),
        "cut off": (200, realm(n=900, at=later), "only 900 items"),
        "other column names": (200, realm(at=later, head="itemId,name,mv,minBuyout,recent,historical,updatedAt"), "no column marketValue"),
        "in gold": (200, realm(at=later, price=100000), "times what they were"),
        "older": (200, realm(at="2027-01-01T00:00:00Z"), "older than"),
        "future": (200, realm(at="2027-02-01T00:00:00Z"), "in the future"),
        "words for prices": (200, realm(at=later).replace(b'",10', b'",x10'), "rows can't be read"),
        "not text": (200, b"\xff\xfe\x00\x01" * 500, "not a CSV"),
        "500": (500, b"oops", "HTTPError"),
        "404": (404, b"gone", "HTTPError"),
    }
    t = NOW + 8 * 3600
    for n, (what, (code, body, why)) in enumerate(bad.items()):
        SERVE["realm"] = (code, f'"bad{n}"', body)
        SERVE["eu"] = (200, f'"e{n + 2}"', region(at=f"2027-01-02T{n + 1:02}:00:00Z"))
        t += 3600
        line, wrong = tp.run(path, t)
        assert wrong and why in line and "kept the old prices" in line and "eu 1500 items" in line, (what, line)
        now = tp.for_site(path)
        assert (now["prices"], now["updated"]) == (good["prices"], good["updated"]), what
        if code == 200:
            SEEN.clear()
            t += 3600
            assert tp.run(path, t) == ("", False) and SEEN[0][1] == 304, (what, SEEN)
    # half the items gone
    tp.MIN_ITEMS = 10
    SERVE["realm"] = (200, '"few"', realm(n=700, price=1100, at=later))
    line, wrong = tp.run(path, t + 3600)
    assert wrong and "only 700 items, 1500 before" in line, line
    # too big, and nobody there
    tp.MAX_BYTES, big = 1000, tp.MAX_BYTES
    SERVE["realm"] = (200, '"big"', realm(at=later))
    line, wrong = tp.run(path, t + 7200)
    assert wrong and "far too big" in line, line
    tp.MAX_BYTES = big
    # TSM is back: fresh prices again
    SERVE["realm"] = (200, '"r9"', realm(price=1200, at=later))
    line, wrong = tp.run(path, t + 3 * 3600)
    assert not wrong and tp.for_site(path)["prices"]["1"] == [1201, 1200], line
    web.shutdown()
    web.server_close()
    line, wrong = tp.run(path, t + 5 * 3600)
    assert wrong and line.count("kept the old prices") == 2 and tp.for_site(path)["prices"]["1"] == [1201, 1200], line
    # a broken file here is the same as none: fetched anew next time
    with open(path, "w", encoding="utf-8") as f:
        f.write("{ cut")
    assert tp.for_site(path) is None
    assert sorted(os.listdir(tmp)) == ["tsm-prices.json"]
    json.dumps(good)
print("ok: fetch, nothing new, once an hour, 13 kinds of bad answers keep the last good prices, recovery")
