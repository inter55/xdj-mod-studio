#!/usr/bin/env python3
"""classic_press_test.py -- EMULATOR: presses on the BEAT JUMP pads of the deck's own
PERFORM screen (no look), as a real touch panel reports them: first readings beside
the pad or far off, one wild reading while the finger lifts, very short taps
(GitHub #22: "it fails on all jumps ... in all skins, including the classic one").
Every press = exactly one jump and the size page left alone; a swipe turns the page.
NOBJ=1 = without tools/bjqueue (pads alone)."""
import ctypes, os, sys
sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine              # noqa: E402
from emu import panl, fastcpu                # noqa: E402
import repro_freeze as RF, perform_pads as P, bjqueue as BJ   # noqa: E402,E401
m = Machine.load("cache/user_icbto_playing.pkl"); mem = m.mem; bad = []
run = lambda n: m.cpu.run(limit=int(n))      # noqa: E731
MS = 474e3                                   # steps per ms of music
RF.install(m, {"core", "pads", "hc"})
if os.environ.get("NOBJ") != "1": s = BJ.install(mem, emu=True)
run(60e6)


def press(path, hold=250, after=350):
    for x, y, t in path: mem.dev.panel_frame = panl.build_frame(touch=(x, y)); run(t * MS)
    if hold: run(hold * MS)
    mem.dev.panel_frame = panl.build_frame(); run(after * MS)


press([(709, 37, 60)], 0, 500)
press([(P.TAB_X + P.TAB_W // 2, P.TAB_Y[1] + P.TAB_H // 2, 60)], 0, 350)
assert mem.r8(P.PST + 2) == 1, "BEAT JUMP tab"
lib = fastcpu.load_lib(); lib.core_watch_hits.restype = ctypes.c_uint64
lib.core_set_watch(1, (ctypes.c_uint32 * 1)(0x08D4318E)); H = lambda: int(lib.core_watch_hits(0))   # noqa: E731
X = lambda i: P.ITEMS[i][0] + P.ITEMS[i][1] // 2       # noqa: E731
Y = P.HC_Y + P.HC_H // 2; x = X(3); L, W = P.ITEMS[3][0], P.ITEMS[3][1]
a_ = mem.r32(0x0B704A80); run(100 * MS); print("deck clock runs", (mem.r32(0x0B704A80) - a_) / 100, "x")
print("pads", P.ITEMS, "row y", P.HC_Y, P.HC_Y + P.HC_H)
CASES = [("clean press", [(x, Y, 20)], 250, 0, 1, 0),
         ("short tap, 60 ms", [(x, Y, 60)], 0, 0, 1, 0),
         ("very short tap, 35 ms", [(x, Y, 35)], 0, 0, 1, 0),
         ("first reading above the row", [(x, P.HC_Y - 8, 6), (x, Y, 20)], 250, 0, 1, 0),
         ("first reading below the row", [(x, P.HC_Y + P.HC_H + 8, 6), (x, Y, 20)], 250, 0, 1, 0),
         ("the finger takes 25 ms to get there", [(x, P.HC_Y - 10, 25), (x, Y, 20)], 250, 0, 1, 0),
         ("first reading in the gap beside the pad", [(L - 3, Y, 6), (x, Y, 20)], 250, 0, 1, 0),
         ("first reading 70 px off", [(x - 70, Y, 4), (x, Y, 20)], 250, 0, 1, 0),
         ("pressed on the gap between two pads", [(L - 2, Y, 40)], 200, 0, 1, 0),
         ("one wild reading while lifting", [(x, Y, 150), (x + 90, Y, 14)], 0, 0, 1, 0),
         ("the same on the last size page", [(x, Y, 150), (x - 90, Y, 14)], 0, 2, 1, 2),
         ("slow swipe left", [(x, Y, 40)] + [(x - 10 * i, Y, 8) for i in range(1, 9)], 100, 0, 0, 1),
         ("quick swipe left", [(x, Y, 16)] + [(x - 30 * i, Y, 16) for i in range(1, 5)], 0, 0, 0, 1),
         ("very quick swipe left, 60 px a step", [(x, Y, 16)] + [(x - 60 * i, Y, 16) for i in range(1, 4)], 0, 0, 0, 1),
         ("quick swipe right", [(x, Y, 16)] + [(x + 30 * i, Y, 16) for i in range(1, 5)], 0, 1, 0, 0),
         ("well above the row", [(x, P.HC_Y - 24, 60)], 100, 0, 0, 0)]
for t, path, hold, p0, jumps, p1 in CASES:
    mem.w8(P.PST + 1, p0); run(20 * MS); h = H(); press(path, hold); j, pg = H() - h, mem.r8(P.PST + 1)
    for _ in range(6):                       # let a jump land / the queue empty
        if not mem.r32(0x0B6C3E50): break
        run(200 * MS)
    ok = (j, pg) == (jumps, p1) or (jumps and j >= jumps and pg == p1 and os.environ.get("NOBJ") != "1" and j <= jumps + 3)
    print("ok " if ok else "BAD", f"{t}: {j} jump(s), page {pg}", flush=True)
    if not ok: bad.append(t)
from ghosttap_emu import fb_png              # noqa: E402    the pad's light: on while pressed, off after the jump
run(600 * MS); fb_png(m, "screenshots/classic_press_0.png")
mem.dev.panel_frame = panl.build_frame(touch=(x, Y)); run(120 * MS); fb_png(m, "screenshots/classic_press_1.png")
mem.dev.panel_frame = panl.build_frame(); run(1500 * MS); fb_png(m, "screenshots/classic_press_2.png")
from PIL import Image                        # noqa: E402
import numpy as np                           # noqa: E402
P3 = [np.asarray(Image.open(f"screenshots/classic_press_{i}.png").convert("RGB")).astype(int)[P.HC_Y:P.HC_Y + P.HC_H, L:L + W] for i in range(3)]
org = [int(((p[..., 0] > 200) & (p[..., 1] > 90) & (p[..., 1] < 160) & (p[..., 2] < 60)).sum()) for p in P3]
print("lit pixels before / held / after:", org, "row changed after:", int((abs(P3[0] - P3[2]).sum(2) > 30).sum()))
if not (org[1] > org[0] + 40 and org[2] == org[0]): bad.append("pad light")
print("RESULT:", "PASS" if not bad else f"FAIL {bad}"); sys.exit(bool(bad))
