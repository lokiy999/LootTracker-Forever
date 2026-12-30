"""How the addon writes a list of look IDs (docs/FORMAT.md, "Looks"): sorted, each as the step from the one before, in base
36, separated by spaces and cut into strings of at most 190 characters. "a 1 z" = 10, 11, 46."""
import re

LINE = re.compile(r"[0-9a-z]{1,6}(?: [0-9a-z]{1,6})*")
MAX_ID = 10 ** 7


def unpack(lines, most=10 ** 6):
    """-> the IDs, rising; ValueError when the text is anything else"""
    ids, last = [], 0
    for line in lines:
        if not isinstance(line, str) or not LINE.fullmatch(line):
            raise ValueError("not a list of looks")
        for s in line.split(" "):
            step = int(s, 36)
            last += step
            if not step or last > MAX_ID or len(ids) >= most:
                raise ValueError("an impossible look ID")
            ids.append(last)
    return ids


def pack(ids, width=190):
    out, last = [], 0
    for i in sorted(set(ids)):
        n, s = i - last, ""
        while n:
            n, d = divmod(n, 36)
            s = "0123456789abcdefghijklmnopqrstuvwxyz"[d] + s
        last = i
        if out and len(out[-1]) + 1 + len(s) <= width:
            out[-1] += " " + s
        else:
            out.append(s)
    return out
