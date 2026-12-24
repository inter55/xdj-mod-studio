#!/usr/bin/env python3
"""viewengine_issue20_test.py [LOOK] -- GitHub issue 20 (2.0.1, 3000 look), emulated:
eight coloured cue flags on the overview + cues on the big waveform, the knob
zooms, UTILITY > WAVEFORM COLOR switches, UTILITY opened from the MENU pop-up
has its own background, the key as the deck drew it.
Pictures: screenshots/viewengine/i20_LOOK_*.png"""
import os, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
import numpy as np                       # noqa: E402
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
from ghosttap_emu import fb_png          # noqa: E402
import emuinst, repro_freeze as RF, rgb_overview as RO, mysettings as MS   # noqa: E402,E401
from hotcue8_markers_test import screen, COL8                              # noqa: E402
V = sys.argv[1] if len(sys.argv) > 1 else "3000"
FIX = os.environ.get("FIX", os.path.join(os.environ.get("TMPDIR", "/tmp"), "hc_s0", "hc_rb_s0_loaded.pkl"))
bad = []
LEN150 = 0x0BA3C050


def chk(ok, t):
    print("  ok  " if ok else "  BAD ", t, flush=True)
    if not ok: bad.append(t)


def start(snap):
    global m, mem
    m = Machine.load(snap); mem = m.mem
    RF.install(m, {"core", "pads", "hc"})
    # this state has no audio chip and so no track length: the waveforms are only
    # drawn when their data is as long as the track. Give it the real one.
    x = mem.r32(0x09826BE4) + 0x13B8
    for i in range(mem.r32(x)):
        e = x + 4 + 16 * i
        if mem.r32(e + 4) == 0x35565750:
            q = mem.r32(e + 12); be = lambda k: int.from_bytes(bytes(mem.r8(q + k + j) for j in range(4)), "big")
            mem.w32(LEN150, (be(8) - be(4)) // 2)
    return emuinst.install(mem, V)


def run(n, keys=()):
    mem.dev.panel_frame = panl.build_frame(keys=list(keys)); m.cpu.run(limit=int(n))


def key(k, hold=14e6, after=150e6): run(hold, [k]); run(after)


def rot(n):
    for _ in range(abs(n)):
        mem.w16(panl.ROTARY_COUNTER, (mem.r16(panl.ROTARY_COUNTER) + (1 if n > 0 else -1)) & 0xFFFF); run(16e6)
    run(60e6)


def shot(t): fb_png(m, f"screenshots/viewengine/i20_{V}_{t}.png"); return screen(m).copy()


mode = lambda: mem.r32(0x0BA371D4)       # noqa: E731
s = start(FIX)
run(60e6)
for _ in range(4):
    if mode() == 1: break
    key("Browse" if mode() == 2 else "Back")
key("Browse"); key("Browse")             # the deck paints its overview again = the mods see the track
if mode() != 1: key("Back")
run(200e6)
def ovbox(sym):
    b = mem.r32(s[sym]); o = b + mem.r32(b + 36)
    return [int.from_bytes(bytes(mem.r8(o + 2 * i + j) for j in (0, 1)), "little", signed=True) for i in range(4)]


def flags(box):                          # a picture may be caught while it is being put together
    for _ in range(12):
        t = screen(m)[max(0, box[1] - 9):box[1], max(0, box[0] - 8):box[2] + 8]
        n = [int((t == c).sum()) for c in COL8]
        if all(x >= 10 for x in n): break
        run(3.3e6)
    return n


ob = ovbox("ve_blob")
wb = [int.from_bytes(bytes(mem.r8(mem.r32(s["ve_blob"]) + mem.r32(mem.r32(s["ve_blob"]) + 32) + 2 * i + j) for j in (0, 1)), "little", signed=True) for i in range(4)]
a = shot("cues")
cnt = flags(ob)
chk(mode() == 1 and all(x >= 10 for x in cnt), f"eight coloured cue flags over the overview {cnt}")
big = a[wb[1]:wb[3], wb[0]:wb[2]]
print("   cue colours on the big waveform:", [int((big == c).sum()) for c in COL8])
z0 = mem.r32(0x0C0E6BCC); rot(1); b = shot("zoom1"); z1 = mem.r32(0x0C0E6BCC); rot(-3); c = shot("zoom3")
w = lambda p: p[wb[1]:wb[3], wb[0]:wb[2]]                        # noqa: E731
chk(z1 == z0 + 1 and (w(a) != w(b)).sum() > 500 and (w(b) != w(c)).sum() > 500, f"the knob zooms ({z0} -> {z1} -> {mem.r32(0x0C0E6BCC)})")
chk(all(x >= 10 for x in flags(ob)), "the flags stay while the knob turns")
rot(2)
key("MenuUtility"); run(60e6, ["MenuUtility"]); run(240e6, ["MenuUtility"]); run(100e6); p = shot("util_from_popup")
chk(mode() == 6, f"UTILITY open ({mode()})")
key("MenuUtility"); key("MenuUtility", hold=300e6, after=100e6)
if mode() != 6: key("MenuUtility", hold=300e6, after=100e6)
q = shot("util_direct")
n = flags(ovbox("ve_blob8")); chk(all(x >= 10 for x in n), f"coloured flags on the UTILITY page too {n}")
box = lambda x: x[80:318, 110:780]                                # noqa: E731
chk(mode() == 6 and (box(p) != box(q)).mean() < .01, f"same UTILITY page either way ({(box(p) != box(q)).mean():.4f} differs)")
chk(mem.r32(s["ve_bad"]) == 0, "engine fine")
s = start("cache/user_icbto_playing.pkl")          # a real playing track: waveform setting, key
run(60e6); key("Browse"); key("Browse"); run(200e6)
if mode() != 1: key("Back")
pics = []
for i, n in ((0, "blue"), (1, "rgb"), (2, "3band")):
    mem.w8(RO.MODE_ADDR, i); run(120e6); pics.append(shot("wave_" + n))
o = lambda p: p[ob[1]:ob[3], ob[0]:ob[2]]                        # noqa: E731
# 2026-12-15 deck: 3-BAND stays 3-band even without 3-band data (its RGB is
# split into the look's band colours), BLUE/THEME uses the look's own colour
for i, j, n in ((0, 1, "BLUE / RGB"), (1, 2, "RGB / 3-BAND"), (0, 2, "BLUE / 3-BAND")):
    chk((w(pics[i]) != w(pics[j])).sum() > 500 and (o(pics[i]) != o(pics[j])).sum() > 500, f"{n} differ on both waveforms")
blob = mem.r32(s["ve_blob"]); acc = mem.r32(blob + 40) >> 16
def near(p, c):                         # RGB565 screen pixels within 1 step of colour c
    p = p.astype(int)
    return int(((abs((p >> 11) - (c >> 11)) <= 1) & (abs((p >> 5 & 63) - (c >> 5 & 63)) <= 2)
                & (abs((p & 31) - (c & 31)) <= 1)).sum())
from PIL import Image
def png565(t):                          # the shown picture (what fb_png saved)
    im = np.array(Image.open(f"screenshots/viewengine/i20_{V}_{t}.png").convert("RGB")).astype(int)
    return (im[..., 0] >> 3 << 11) | (im[..., 1] >> 2 << 5) | (im[..., 2] >> 3)
pb, p3 = png565("wave_blue"), png565("wave_3band")
want = acc if acc != 0xF3C3 else mem.r16(0x0E736150 + 6)   # CDJ looks: the deck's blue
na_w, na_o = near(w(pb), want), near(o(pb), want)
chk(na_w > 300 and na_o > 300, f"BLUE/THEME draws both waveforms in {want:#06x} ({'deck blue' if want != acc else 'the look colour'}; {na_w} / {na_o} px)")
ov_ = mem.r32(blob + 36); pal = [mem.r16(blob + ov_ + 12 + 2 * k) for k in range(1, 4)]
nb = [near(o(p3), c) for c in pal]
chk(sum(x > 50 for x in nb) >= 2, f"3-BAND overview in the look's band colours {nb} (no 3-band data: {mem.r32(s['ve_src6']) == 4})")
txt = bytes(mem.r8(s["ve_key"] + i) for i in range(4)).split(b"\0")[0]
chk(txt == b"F#m", f"the track's key on the screen: {txt}")
print("RESULT:", "PASS" if not bad else f"FAIL {bad}")
sys.exit(bool(bad))
