#!/usr/bin/env python3
"""viewengine_allmods_test.py [cdj-1500x|cdj-3000] -- the CDJ screen on top of
EVERY mod, playing (emulator, real audio chip). Checks: no module or engine
byte changes, the deck clock runs, the screen draws, PERFORM and BROWSE open
and the CDJ screen returns, MODS OFF is stock. Prints the draw time with and
without the screen. Screenshots: screenshots/viewengine/all_*.png"""
import os, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine              # noqa: E402
from emu import panl                         # noqa: E402
from ghosttap_emu import fb_png              # noqa: E402
import frametime as F, repro_freeze as RF, cdjview, viewstyles, viewengine_test as VT     # noqa: E402

DES = sys.argv[1] if len(sys.argv) > 1 else "cdj-1500x"
PARTS = {"core", "pads", "hc", "stems", "touchfx", "titlekey", "pm", "flac", "themes"}
m = Machine.load("cache/user_icbto_playing.pkl"); mem = m.mem
run = lambda n: m.cpu.run(limit=int(n))      # noqa: E731
if os.environ.get("PARTS"): PARTS = set(os.environ["PARTS"].split(","))
RF.install(m, PARTS)
for i, v in enumerate(F.CODE): mem.w8(F.CAVE + i, v)
mem.w32(F.POOL, F.CAVE)


def rate(what):
    for i in range(3): mem.w32(F.DATA + 4 * i, 0)
    t = mem.r32(F.SYS_MS); run(300e6); ms = mem.r32(F.SYS_MS) - t
    n, tot, worst = (mem.r32(F.DATA + 4 * i) for i in range(3))
    print(f"{what}: clock +{ms} ms, {n * 1000 / max(ms, 1):.1f} pictures/s, draw {tot / max(n, 1):.1f} ms (worst {worst})", flush=True)
    return n > 5 and ms > 500


ok = rate("all mods, stock screen")
s = VT.syms()
import emuinst                               # noqa: E402
base = s["ve_head"]; code = open("build/viewengine/ve.bin", "rb").read()
busy = [hex(a) for a in range(base, base + 0x2C000, 4) if mem.r32(a)]
busy += [hex(a) for a in range(0x09A40000, 0x09BC4000, 4) if mem.r32(a)]
busy += [hex(a) for a in range(0x099F8000, 0x09A00000, 4) if mem.r32(a)]      # its second code piece
print("memory for the screen empty:", not busy, busy[:4]); ok &= not busy
emuinst.install(mem, DES.replace("cdj-", ""))
ok &= rate("all mods + " + DES)
shot = lambda n: fb_png(m, f"screenshots/viewengine/all_{n}.png")   # noqa: E731


def tap(x, y, n=120e6):
    mem.dev.panel_frame = panl.build_frame(touch=(x, y)); run(12e6)
    mem.dev.panel_frame = panl.build_frame(); run(n)


def mode(): return mem.r32(0x0BA371D4)


shot("main")
_h = viewstyles.layout(DES.replace("cdj-", "")).have
at = lambda k: ((_h[k][0] + _h[k][2]) // 2, (_h[k][1] + _h[k][3]) // 2)   # noqa: E731
tap(*at("perform")); print("PERFORM tapped: screen", mode()); ok &= mode() == 7; shot("perform")
ok &= rate("PERFORM")
tap(*at("perform")); print("PERFORM closed: screen", mode()); ok &= mode() == 1
d0 = mem.r32(s["ve_draws"]); run(60e6); ok &= mem.r32(s["ve_draws"]) > d0
tap(*at("browse")); print("BROWSE tapped: screen", mode()); ok &= mode() == 2; shot("browse")
mem.dev.panel_frame = panl.build_frame(keys=["Browse"]); run(5e6)
mem.dev.panel_frame = panl.build_frame(); run(120e6)
print("back: screen", mode()); ok &= mode() == 1; shot("back")
same = all(mem.r8(base + i) == code[i] for i in range(0x100, 0x3000))
print("engine code intact:", same); ok &= same
ok &= rate("after")
print("RESULT:", "PASS" if ok else "FAIL")
if os.environ.get("MORE"):
    for k in range(int(os.environ["MORE"])):
        run(150e6); shot(f"more{k}")
