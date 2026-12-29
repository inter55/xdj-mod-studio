#!/usr/bin/env python3
"""viewengine_rgbload_test.py [LOOK] -- GitHub #20 (2026-12-16): with RGB set, a
freshly loaded track showed 3-BAND on the big waveform until MENU. Right after
a load the private RGB copy (rgb_overview SLOT4/5, filled by the stock
overview when it repaints) is often still empty. Emulated by emptying it while
the track plays; the look must still draw RGB. VE_DIR= picks the engine build."""
import os, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
import emuinst, repro_freeze as RF, rgb_overview as RO   # noqa: E402,E401
from hotcue8_markers_test import screen  # noqa: E402
import numpy as np                       # noqa: E402
V = sys.argv[1] if len(sys.argv) > 1 else "3000"
D = os.environ.get("VE_DIR", "build/viewengine")
m = Machine.load("cache/user_icbto_playing.pkl"); mem = m.mem
RF.install(m, {"core", "pads", "hc"})
s = emuinst.install(mem, V, d=D)
def run(n, keys=()):
    mem.dev.panel_frame = panl.build_frame(keys=list(keys)); m.cpu.run(limit=int(n))
def key(k): run(14e6, [k]); run(150e6)
run(60e6); key("Browse"); key("Browse"); run(200e6)
if mem.r32(0x0BA371D4) != 1: key("Back")
mem.w8(RO.MODE_ADDR, 1); run(150e6); rgb = screen(m).copy()
mem.w8(RO.MODE_ADDR, 2); run(150e6); band = screen(m).copy()
mem.w8(RO.MODE_ADDR, 1); run(60e6)
tag5 = mem.r32(RO.SLOT5)
for a in (RO.SLOT4, RO.SLOT5):           # the copy is empty again, as right after a load
    for i in range(0, 64, 4): mem.w32(a + i, 0)
run(300e6); after = screen(m).copy()
# 3-BAND draws in a handful of colours, RGB in very many: a look's own buttons may
# have one of its band colours, so count colours, and only where its waveform is
BOX = {"3000": (142, 268), "1500x": (120, 306), "club": (98, 238), "retro": (106, 236), "minimal": (64, 330),
       "studio": (72, 261), "big-wave": (44, 303)}[V.split("+")[0]]
def colours(p): return len(np.unique(p[BOX[0]:BOX[1]]))
r, b3, a_ = colours(rgb), colours(band), colours(after)
slots = mem.r32(RO.SLOT5) == tag5 != 0
print(f"  colours in the waveform: RGB {r}, 3-BAND {b3}, RGB after emptying the copy {a_}; copy refilled: {slots}")
ok = r > 1.5 * b3 and a_ > (r + b3) / 2 and slots
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(not ok)
