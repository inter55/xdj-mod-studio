#!/usr/bin/env python3
"""viewengine_grid_test.py LOOK... -- the deck's own GRID ADJUST (hold the knob,
turn it) must move the beat lines of our looks as far as the deck moves its
own: measured in the pictures, distance bar line -> kick, before and after
+60 ms. Also: the look says GRID +60 ms, and the title is back afterwards."""
import os
import sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ["XDJ_DECK_SOUND"] = "0"
import numpy as np                           # noqa: E402
from PIL import Image                        # noqa: E402
from emu.machine import Machine              # noqa: E402
from emu import panl                         # noqa: E402
from ghosttap_emu import fb_png              # noqa: E402
GRIDON, OFF = 0x0C0E6BC4, 0x0BA3C054
WAVE = {"classic": (118, 190, 612, 290, 190, 290), "3000": (4, 160, 790, 250, 143, 151), "1500x": (4, 145, 790, 240, 122, 130)}     # x0, y0, x1, y1, rows of the bar lines
bad = 0


def gap(png, box):
    """mean distance (px) of the red bar lines from the start of the kick next to them, and the beat length in px"""
    p = np.asarray(Image.open(png).convert("RGB")).astype(int)
    a, r = p[box[1]:box[3], box[0]:box[2]], p[box[4]:box[5], box[0]:box[2]]
    red = ((r[..., 0] > 90) & (r[..., 0] > 2 * r[..., 2]) & (r[..., 0] > 2 * r[..., 1])).sum(0) > len(r) * .5
    lit = ((a[..., 2] > 90) & (a[..., 2] > a[..., 0])).sum(0).astype(float)
    rise = lit[2:] - lit[:-2]                                  # a kick starts where the height jumps
    on = [i + 1 for i in range(2, len(rise) - 2) if rise[i] > .35 * lit.max() and rise[i] == rise[max(0, i - 6):i + 7].max()]
    on = [x for i, x in enumerate(on) if i == 0 or x - on[i - 1] > 6]
    x = np.flatnonzero(red); lines = [v for i, v in enumerate(x) if i == 0 or v - x[i - 1] > 2]
    beat = float(np.median(np.diff(on)))
    d = [min((l - o for o in on), key=abs) for l in lines if any(abs(l - o) < beat / 2 for o in on)]
    return float(np.mean(d)), beat, len(d)


for look in sys.argv[1:] or ["classic", "3000", "1500x"]:
    m = Machine.load("cache/emu_dsp_playing7.pkl"); mem = m.mem
    if look != "classic":
        import emuinst
        emuinst.install(mem, look)
    os.makedirs("screenshots/viewengine", exist_ok=True)

    def run(n, **k): mem.dev.panel_frame = panl.build_frame(**k); m.cpu.run(limit=int(n))
    def rot(n):
        for _ in range(abs(n)): mem.w16(0x0B6C7B48, (mem.r16(0x0B6C7B48) + (1 if n > 0 else -1)) & 0xFFFF); run(4e6)
    def pic(t):
        f = f"screenshots/viewengine/grid_{look}_{t}.png"; fb_png(m, f); return f
    def knob(): run(260e6, keys=["RotaryPush"]); run(30e6)
    run(40e6); knob(); on = mem.r32(GRIDON); g0, beat, n0 = gap(pic("0"), WAVE[look])
    rot(60); run(30e6); off = mem.r16(OFF); g1, _, n1 = gap(pic("60"), WAVE[look])
    per = (mem.r32(0x0BA3C068) - mem.r32(0x0BA3C060)) / beat
    knob(); run(20e6); pic("off")
    ok = on == 1 and off == 60 and mem.r32(GRIDON) == 0 and n0 and n1 and abs((g1 - g0) * per - 60) < per * 1.3
    print(f"  {'ok  ' if ok else 'FAIL'} {look}: GRID {on}, deck says {off} ms, lines moved {(g1 - g0) * per:.0f} ms ({n0}/{n1} bars, {per:.1f} ms a pixel)")
    bad += not ok
print("RESULT:", "FAIL" if bad else "PASS"); sys.exit(bool(bad))
