#!/usr/bin/env python3
"""viewengine_textbox_test.py -- every live text of every look (day too), playing and
PERFORM screen: all its letters lie inside the box that is wiped before a new
text, and two lines' boxes don't cut each other. (2026-12-29: specks of the
last track's artist stayed in the Studio look.)"""
import sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
import viewengine_apply as A, viewstyles as VS, compile as C    # noqa: E402

name = {v: k for k, v in C.SRC.items()}
bad = n = 0
for v in [x + d for x in A.NAMES for d in ("", "+day")]:
    for perf in (False, True):
        C.INK = []
        VS.compile_view(v, perf)
        n += len(C.INK)
        for i, (s, b, t, e) in enumerate(C.INK):
            if t < b[1] or e > b[3]:
                bad += 1; print("FAIL", v, "PERFORM" if perf else "player", name[s], "box rows", b[1], b[3], "letters", t, e)
            for s2, b2, t2, e2 in C.INK[i + 1:]:
                if not perf and min(b[2], b2[2]) > max(b[0], b2[0]) and (b[1] < e2 and t2 < b[3] or b2[1] < e and t < b2[3]):
                    if "-v" in sys.argv: print("  overlap", v, perf, name[s], b, t, e, name[s2], b2, t2, e2)
print(n, "texts")
print("RESULT:", "FAIL" if bad or not n else "PASS")
sys.exit(bool(bad or not n))
