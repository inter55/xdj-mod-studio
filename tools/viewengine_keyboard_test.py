#!/usr/bin/env python3
"""viewengine_keyboard_test.py [LOOK] [search|history|calib] -- the deck's keyboard (BROWSE >
SEARCH, UTILITY > HISTORY NAME; GitHub #21) in a look: our keys are up, EVERY key on
both pages types what it shows and lights while held, the look is whole again after.
TOUCH DISPLAY CALIBRATION (#22) stays the deck's own screen. Without a part: all three."""
import os, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
import numpy as np                           # noqa: E402
from PIL import Image                        # noqa: E402
from emu.machine import Machine              # noqa: E402
from emu import panl                         # noqa: E402
from ghosttap_emu import fb_png              # noqa: E402
import emuinst, listview                     # noqa: E402
look = sys.argv[1] if len(sys.argv) > 1 else "3000"; parts = sys.argv[2:] or ["search", "history", "calib"]; bad = []
OUT = os.environ.get("OUT", "screenshots/viewengine")
KBUP, KEY, CAL = 0x0BA3721C, 0x0BA37220, 0x0BA37254
MODEW = 0x0BA371D4


def check(ok, what):
    print("ok " if ok else "BAD", look, what, flush=True)
    if not ok: bad.append(what)


class Deck:
    def __init__(self, v):
        self.m = Machine.load("cache/user_icbto_playing.pkl"); self.mem = self.m.mem; self.v = v or "stock"
        self.s = emuinst.install(self.mem, v) if v else None
        self.run(60e6)

    def run(self, n): self.m.cpu.run(limit=int(n))

    def key(self, k, hold=14e6, after=120e6):
        self.mem.dev.panel_frame = panl.build_frame(keys=[k]); self.run(hold); self.mem.dev.panel_frame = panl.build_frame(); self.run(after)

    def rot(self, n):
        for _ in range(abs(n)):
            self.mem.w16(panl.ROTARY_COUNTER, (self.mem.r16(panl.ROTARY_COUNTER) + (1 if n > 0 else -1)) & 0xFFFF); self.run(14e6)
        self.run(40e6)

    def touch(self, x, y, hold=16e6, after=14e6):
        """-> the deck's word for the held key, halfway"""
        self.mem.dev.panel_frame = panl.build_frame(touch=(x, y)); self.run(hold); w = self.mem.r32(KEY)
        self.mem.dev.panel_frame = panl.build_frame(); self.run(after)
        return w

    def typed(self):
        b = bytes(self.mem.r8(KEY + 4 + i) for i in range(48))
        return b.split(b"\0")[0].decode("latin1")

    def shot(self, t):
        f = f"{OUT}/kbd_{self.v}_{t}.png"; fb_png(self.m, f)
        return np.asarray(Image.open(f).convert("RGB")).astype(int)

    def ours(self):
        d = self.mem.r32(self.s["ve_draws"]); self.run(40e6)
        return self.mem.r32(self.s["ve_draws"]) - d


def rects(d):
    """{(page, n): x0 y0 x1 y1} + colours from the design in the deck"""
    r32, r16 = d.mem.r32, d.mem.r16
    b = r32(d.s["ve_blob8"]); pg = b + r32(b + 4); k = pg + r16(pg + 22)
    return {(p, n): [r16(k + 12 + 232 * p + 8 * n + 2 * j) for j in range(4)] for p in (0, 1) for n in range(29)}


def rgb(c): return np.array([(c >> 11) << 3, (c >> 5 & 63) << 2, (c & 31) << 3])


def keys_up(d, t):
    p = d.shot(t); b = d.mem.r32(d.s["ve_blob8"]); pg = b + d.mem.r32(b + 4); k = pg + d.mem.r16(pg + 22)
    face = rgb(d.mem.r16(k + 8)); n = 0
    for (page, i), r in rects(d).items():
        if page == (d.mem.r32(KEY) & 1):
            n += (abs(p[r[1]:r[3], r[0]:r[2]] - face).sum(2) < 24).mean() > .4
    check(n == 29 and d.ours() > 0, f"{t}: {n} of 29 of our keys on the screen")
    return p


def lit(d, page, n, t):
    r = rects(d)[(page, n)]; b = d.mem.r32(d.s["ve_blob8"]); pg = b + d.mem.r32(b + 4); k = pg + d.mem.r16(pg + 22)
    d.mem.dev.panel_frame = panl.build_frame(touch=((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)); d.run(50e6)
    p = d.shot(t); q = (abs(p[r[1]:r[3], r[0]:r[2]] - rgb(d.mem.r16(k + 10))).sum(2) < 24).mean()
    d.mem.dev.panel_frame = panl.build_frame(); d.run(40e6)
    check(q > .4, f"{t}: the held key is lit ({q:.0%})")


def every_key(d):
    """each key on both pages: the deck sees the very key our picture shows"""
    wrong = []
    for page in (0, 1):
        for n in [*range(1, 29)]:
            if n == 28: continue                       # delete below
            r = rects(d)[(page, n)]; w = d.touch((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)
            ch = " " if n == 27 else listview.NUMID[n - 1] if page else chr(64 + n); c = d.typed()[-1:]
            if w != (n << 16 | page) or c != ch: wrong.append((page, n, hex(w), ch, c))
            if n % 4 == 0:                             # keep the name short
                q = rects(d)[(page, 28)]
                for _ in range(4): d.touch((q[0] + q[2]) // 2, (q[1] + q[3]) // 2)
        r = rects(d)[(page, 0)]; w = d.touch((r[0] + r[2]) // 2, (r[1] + r[3]) // 2, after=60e6)
        if w >> 16: wrong.append((page, "123", hex(w)))
        if d.mem.r32(KEY) & 1 == page: wrong.append((page, "page did not change"))
    check(not wrong, f"every key on both pages is the one it shows {wrong[:6] or ''}")


d = Deck(look)
if "search" in parts:
    d.key("Browse", hold=500e6); check(d.mem.r32(KBUP) == 1, "SEARCH open")
    keys_up(d, "search"); lit(d, 0, 17, "search_Q"); d.shot("search_found")
    r = rects(d)[(0, 0)]; d.touch(50, 438, after=80e6); keys_up(d, "numbers"); lit(d, 1, 2, "numbers_1"); d.touch(50, 438, after=80e6)
    every_key(d)
    d.key("Back"); check(d.mem.r32(KBUP) == 0 and d.ours() > 0, "keyboard closed, our list"); d.shot("list")
if "history" in parts:
    d.key("MenuUtility", hold=700e6); before = d.shot("utility"); d.rot(6); d.key("RotaryPush")
    check(d.mem.r32(KBUP) == 2, "HISTORY NAME open"); keys_up(d, "history_name"); lit(d, 0, 1, "history_A")
    if "search" not in parts: every_key(d)
    d.key("Back"); d.rot(-6); p = d.shot("utility2")
    diff = float((abs(p[395:] - before[395:]).sum(2) > 60).mean())
    check(d.mem.r32(KBUP) == 0 and d.ours() > 0 and diff < .05, f"keyboard closed, the lower part is back ({diff:.1%} differs)")
if "calib" in parts:
    own = Deck(None); pics = []
    for x in (d, own):
        if x.mem.r32(MODEW) != 6: x.key("MenuUtility", hold=700e6)
        x.rot(12 if x.v == "stock" or "history" not in parts else 12); x.key("RotaryPush"); pics.append(x.shot("calibration"))
    check(d.mem.r32(CAL) == 1 and own.mem.r32(CAL) == 1, "calibration open")
    diff = float((abs(pics[0][380:] - pics[1][380:]).sum(2) > 40).mean())
    check(diff < .01 and d.ours() == 0, f"calibration is the deck's own screen ({diff:.1%} differs)")
    d.key("Back"); check(d.ours() > 0, "our page again")
print("RESULT:", "PASS" if not bad else f"FAIL {bad}"); sys.exit(bool(bad))
