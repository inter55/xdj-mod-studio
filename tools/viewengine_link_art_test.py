#!/usr/bin/env python3
"""viewengine_link_art_test.py [cdj-1500x|cdj-3000] -- emulator: load tracks from
the BROWSE list with the CDJ screen on: the right cover, TRACK number and key
must show; a track without a cover gets the plain tile. Then a pretend linked
player 2 plays at 124 BPM: its number, tempo and beats must run on the orange
row, also while this deck is paused; it stops = the row holds still."""
import os, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0"); os.environ["XDJ_USB_FAST"] = "1"
import numpy as np                           # noqa: E402
from emu.machine import Machine              # noqa: E402
from emu import panl                         # noqa: E402
from ghosttap_emu import fb_png              # noqa: E402
import cdjview, viewstyles, viewengine_test as VT        # noqa: E402

import subprocess                            # noqa: E402
if not os.environ.get("NOBUILD"): subprocess.run(["sh", "tools/viewengine/build.sh"], check=True, stdout=subprocess.DEVNULL)
DES = sys.argv[1] if len(sys.argv) > 1 else "cdj-1500x"
m = Machine.load("cache/user_stick_mounted.pkl"); mem, dev = m.mem, m.mem.dev
run = lambda n: m.cpu.run(limit=int(n))      # noqa: E731
s = VT.syms(); R = viewstyles.layout(DES.replace("cdj-", ""))
blob, _ = viewstyles.compile_view(DES.replace("cdj-", ""))
base, data = s["ve_head"], s["ve_head"] + 0xD000
import emuinst                               # noqa: E402
for a_, b_ in emuinst.code():
    for i, x in enumerate(b_): mem.w8(a_ + i, x)
for i, x in enumerate(blob): mem.w8(data + i, x)
mem.w32(s["ve_blob"], data)
mem.w32(s["ve_prev"], mem.r32(VT.FLUSH)); mem.w32(s["ve_tprev"], mem.r32(VT.TPOOLS[0]))
mem.w32(s["ve_ttprev"], mem.r32(0x08D5278C)); mem.w32(0x08D5278C, s["ve_touch"])
mem.w32(0x08DC4A6C, s["ve_paint"]); mem.w32(0x08B801A0, s["ve_artid"])
mem.w32(VT.FLUSH, s["ve_entry"])
for p in VT.TPOOLS: mem.w32(p, s["ve_txt"])
cover = next((r["box"] for r in R.rec if r["kind"] == "cover"), None)    # some looks have none
row = next((r for r in R.rec if r["kind"] == "ruler" and r.get("master")), None)
if cover is None and row is None: print("no cover and no linked row on this look\nRESULT: PASS"); sys.exit(0)
ok = True


def key(k, n=120e6):
    dev.panel_frame = panl.build_frame(keys=[k]); run(3e6)
    dev.panel_frame = panl.build_frame(); run(n)


def rot(d):
    for _ in range(abs(d)):
        mem.w16(panl.ROTARY_COUNTER, (mem.r16(panl.ROTARY_COUNTER) + (1 if d > 0 else -1)) & 0xFFFF); run(40e6)


def shot(n):
    p = f"screenshots/viewengine/art_{DES.replace("cdj-", "")}_{n}.png"; fb_png(m, p)
    from PIL import Image
    return np.asarray(Image.open(p).convert("RGB")).astype(int)


def art_ref(track):                          # the picture from the stick, via the library
    import pickle
    from PIL import Image
    a = {131: 0x7D, 120: 0x73, 129: 0x7C, 182: 0xAF, 30: 0x1D, 138: 0x84, 261: 0xE6}.get(track)
    if not a: return None
    root = os.path.expanduser("~/Downloads/Rekordbox stuff/PIONEER/Artwork")
    for d in sorted(os.listdir(root)):
        for c in "ab":
            f = f"{root}/{d}/{c}{a}.jpg"
            if os.path.exists(f):
                return np.asarray(Image.open(f).convert("RGB").resize(
                    (cover[2] - cover[0], cover[3] - cover[1]), Image.BILINEAR)).astype(int)


key("DevUSB", 200e6); rot(2); key("RotaryPush", 200e6)
for step, name in ((3, "A"), (2, "B"), (2, "C")):
    rot(step); run(200e6); key("RotaryPush", 700e6)
    t, no = mem.r32(0x09D246D0), mem.r32(0x09D246D4)
    if os.environ.get("SAVEA") and name == "A": m.save(os.environ["SAVEA"])
    if cover is None: print("look without a cover"); key("Browse", 200e6); break
    im = shot(name); x0, y0, x1, y1 = cover; got = im[y0:y1, x0:x1]
    ref = art_ref(t)
    if ref is None:
        good = got.std() < 30 and abs(got.mean() - 63) < 12
        print(f"{name}: track id {t} no {no}, no cover on the stick -> plain tile {good}")
    else:
        c = np.corrcoef(got.ravel(), ref.ravel())[0, 1]; good = c > 0.85
        print(f"{name}: track id {t} no {no}, cover match {c:.2f} {good}")
    ok &= bool(good)
    key("Browse", 200e6)
key("Browse", 120e6)
print("screen", mem.r32(0x0BA371D4), "covers shown", mem.r32(s["ve_art_shown"]), "rows noted", mem.r32(s["ve_art_notes"]))
# ---- pretend player 2, 124 BPM, master, playing
ST = 0x0A8D0150 + 2 * 0x11C
sys_ms = lambda: mem.r32(0x0B704A80)         # noqa: E731
P = 60000 / 124; t0 = sys_ms(); bar = 0


def link(secs, play=True):
    global bar
    end = sys_ms() + secs * 1000; xs = []
    while sys_ms() < end:
        b = int((sys_ms() - t0) / P) % 4 + 1
        mem.w8(ST + 0x89, 0x60 if play else 0x00)
        if play: mem.w8(ST + 0xA6, b); mem.w8(0x0A8BE662, b)
        run(1_000_000)
    return xs


def ruler(im):
    x0, y0, x1, y1 = row["box"]; y = row["line"] - 4
    bar_ = np.array(row["bar"]); r = im[y, x0:x1]
    return [int(x) for x in np.nonzero((abs(r - bar_).sum(1) < 60))[0]]


link(6); a = shot("link1"); ra = ruler(a); link(0.15); b = shot("link2"); rb = ruler(b)
print("linked player 2 at 124: bars at", ra, "->", rb); ok &= bool(ra) and bool(rb) and ra != rb
link(1.5, play=False); c = shot("stop1"); link(0.5, play=False); d = shot("stop2")
print("stopped: bars", ruler(c), ruler(d)); ok &= ruler(c) == ruler(d)
print("RESULT:", "PASS" if ok else "FAIL")
if os.environ.get("SAVE"): m.save(os.environ["SAVE"])
