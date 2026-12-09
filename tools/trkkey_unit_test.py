#!/usr/bin/env python3
"""trkkey_unit_test.py -- the PERFORM pads' key parser (perform_pads
TRKKEY_SRC) on an emulated SH-4: keys parse, a TITLE does not (the buffer
at TRK_KEYSTR is the title widget's shared text; a keyless track leaves its
title there -- "Get Lucky" used to show as G). RESULT: PASS / FAIL."""
import sys
sys.path[:0] = [".", "tools"]
import perform_pads as PP
from shasm import assemble
from sh4box import run_code, RAM_BASE

BUF = RAM_BASE + 0x8000
src = PP.TRKKEY_SRC.replace(f"{PP.TRK_KEYSTR:#x}", f"{BUF:#x}")
code = assemble(src)
NAMES = "C C# D D# E F F# G G# A A# B".split()


def want(text):
    import re
    m = re.fullmatch(r"([A-G])([#b]?)(m?)", text)
    if m:
        t = "C D EF G A B".index(m[1]) + {"#": 1, "b": -1, "": 0}[m[2]]
        return 1 + 2 * (t % 12) + (m[3] == "m")
    m = re.fullmatch(r"(\d{1,2})([AB])", text)
    if m and 1 <= int(m[1]) <= 12:
        n = int(m[1]) - 1
        t = (7 * n + (8 if m[2] == "A" else 11)) % 12
        return 1 + 2 * t + (m[2] == "A")
    return 0


cases = [n + s for n in NAMES if "#" not in n for s in ("", "m", "#", "#m", "b", "bm")]
cases += [f"{i}{c}" for i in range(1, 13) for c in "AB"]
titles = ["Get Lucky", "Amazing", "Bad Boy", "Cheers!", "Dm Radio", "F#mix",
          "Ab now", "Em ", "Gm2", "A B", "Hello", "", "13A"]
ok = True
for t in cases + titles:
    data = {BUF: (t.encode("utf-16-le") + b"\0\0") + b"X\0Y\0"}
    c, mem, res = run_code(code, data=data)
    got = c.b0[0] if hasattr(c, "b0") else None
    try:
        got = c.r[0]
    except Exception:
        pass
    exp = want(t)
    if got != exp:
        ok = False
        print(f"FAIL {t!r}: got {got} want {exp}")
print(f"{len(cases)} keys + {len(titles)} titles checked")
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
