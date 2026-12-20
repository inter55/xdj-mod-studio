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
blob = mem.r32(s["ve_blob"]); ov_ = mem.r32(blob + 36)
pal = [mem.r16(blob + ov_ + 12 + 2 * k) for k in range(1, 4)]   # the look's band colours
def bandpx(p):                           # big-waveform pixels in the 3-band colours
    p = p[60:330, :].astype(int); n = 0
    for c in pal:
        n += int(((abs((p >> 11) - (c >> 11)) <= 1) & (abs((p >> 5 & 63) - (c >> 5 & 63)) <= 2)
                  & (abs((p & 31) - (c & 31)) <= 1)).sum())
    return n
r, b3, a_ = bandpx(rgb), bandpx(band), bandpx(after)
slots = mem.r32(RO.SLOT5) == tag5 != 0
print(f"  band-colour px: RGB {r}, 3-BAND {b3}, RGB after emptying the copy {a_}; copy refilled: {slots}")
ok = b3 > 4 * max(r, 50) and a_ < (r + b3) / 2 and slots
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(not ok)
