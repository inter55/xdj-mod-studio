#!/usr/bin/env python3
"""viewengine_finekey_test.py [LOOK] -- the KEY SHIFT tab of a look with fine steps
(+1.02 ...): tab again = step 0.10, again = 0.01; and the key line on the main screen."""
import os, subprocess, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine              # noqa: E402
from emu import panl                         # noqa: E402
from ghosttap_emu import fb_png              # noqa: E402
import cdjview, viewstyles as VS, emuinst, repro_freeze as RF, perform_pads as P     # noqa: E402

if not os.environ.get("NOBUILD"):
    subprocess.run(["sh", "tools/viewengine/build.sh"], check=True, stdout=subprocess.DEVNULL)
DES = sys.argv[1] if len(sys.argv) > 1 else "cdj-1500x"
V = DES.replace("cdj-", "")
m = Machine.load("cache/user_icbto_playing.pkl"); mem = m.mem
run = lambda n: m.cpu.run(limit=int(n))      # noqa: E731
RF.install(m, {"core", "pads", "hc", "stems", "touchfx", "titlekey", "pm", "flac", "themes"})
# the swipe / REC module (repro_freeze has no copy), with the emulator's clock factor
OUT = os.path.abspath(os.environ.get("TMPDIR", "/tmp") + "/hcpad_emu"); os.makedirs(OUT, exist_ok=True)
subprocess.run(["sh", "tools/hcpad/build.sh"], check=True, stdout=subprocess.DEVNULL,
               env=dict(os.environ, HP_OUT=OUT, HP_CFLAGS="-DHOLD_MS=900u -DREC_GAP_MS=2400u"))
hs = {x.split()[2].lstrip("_"): int(x.split()[0], 16) for x in open("build/hotcue8/hc.syms") if len(x.split()) == 3}
mem.w32(hs["hc_tprev"], mem.r32(0x08D5278C)); mem.w32(0x08D5278C, hs["hc_tentry"]); mem.w32(hs["hc_armed"], 1)
ps = {x.split()[2].lstrip("_"): int(x.split()[0], 16) for x in open(OUT + "/hp.syms") if len(x.split()) == 3}
for i, b in enumerate(open(OUT + "/hp.bin", "rb").read()): mem.w8(0x09793000 + i, b)
mem.w32(ps["hp_prev_touch"], mem.r32(0x08D5278C)); mem.w32(0x08D5278C, ps["hp_touch_entry"])
s = emuinst.install(mem, V)
R = VS.layout(V, True)
it = {(r["k"], r["idx"]): r["box"] for r in R.rec if r["kind"] == "item"}
T = dict(zip(cdjview.TABS, [it[(cdjview.K_TAB, i)] for i in range(1, 7)]))
mode = lambda: mem.r32(0x0BA371D4)           # noqa: E731
bad = []


def chk(ok, what):
    print("  ok  " if ok else "FAIL  ", what, flush=True)
    if not ok: bad.append(what)


def shot(n): fb_png(m, f"screenshots/viewengine/perf_{V}_{n}.png")


def tap(r, hold=14e6, after=60e6, slide=0, probe=None):
    x, y = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    got = []
    mem.dev.panel_frame = panl.build_frame(touch=(x, y))
    for k in range(int(hold / 1e6)):
        if slide and k > hold / 2e6: mem.dev.panel_frame = panl.build_frame(touch=(x + slide, y))
        for _ in range(8 if probe else 1):      # key bits are rebuilt every panel frame: look often
            run(1e6 / (8 if probe else 1))
            if probe: got.append(probe())
    mem.dev.panel_frame = panl.build_frame()
    for k in range(int(after / 1e6)):
        for _ in range(8 if probe and k < 30 else 1):
            run(1e6 / (8 if probe and k < 30 else 1))
            if probe: got.append(probe())
    return got


run(60e6)
tap((VS.layout(V) if mode() == 1 else R).have["perform"], after=150e6)
chk(mode() == 7, f"PERFORM opens from its button (screen {mode()})")
d0 = mem.r32(s["ve_draws"]); run(60e6)
chk(mem.r32(s["ve_draws"]) > d0, "the CDJ PERFORM screen draws")
shot("hotcue")
PMODE = P.PST + 2
KB = 0x0B6C7A28
keys = lambda: bytes(mem.r8(KB + i) for i in range(84, 108))       # noqa: E731
idle = keys()


def pressed(g, byte, bit): return any(k[byte - 84] & bit for k in g)


import touchfx as TF                         # noqa: E402
ts = TF.syms(); mem.w32(ts["tfx_engine"], 2); mem.w16(TF.NOPSITE, 9)
fine = lambda: ((mem.r32(ts["tfx_fine"]) + 128) & 255) - 128       # noqa: E731
key = lambda: ((mem.r8(P.RTKEY) ^ 128) - 128) * 100 + fine()       # noqa: E731
K = [it[(cdjview.K_KEY, i)] for i in range(3)]
tap(T["KEY SHIFT"]); tap(T["HOT CUE"]); tap(T["KEY SHIFT"])
chk(mem.r32(ts["tfx_step"]) == 100, "opening the tab does not change the step")
if mem.r8(0x0B6C4308) != 1: tap(K[2], after=90e6)
tap(K[2], after=30e6); chk(key() == 100, f"whole step: {key()}")
tap(T["KEY SHIFT"]); chk(mem.r32(ts["tfx_step"]) == 10, "tab again: 0.10")
tap(T["KEY SHIFT"]); chk(mem.r32(ts["tfx_step"]) == 1, "and again: 0.01")
tap(K[2], after=30e6); tap(K[2], after=60e6); chk(key() == 102, f"two fine steps: {key()}"); shot("finekey")
run(30e6); chk(mem.r32(TF.KEYWORD) == 0xC0000000 | 102, f"word {mem.r32(TF.KEYWORD):#x}")
tap(R.have["perform"], after=150e6); chk(mode() == 1 and key() == 102, f"main screen, key still {key()}"); shot("finekey_main")
tap(VS.layout(V).have["perform"], after=150e6); tap(K[1], after=60e6); chk(key() == 0, f"middle pad: {key()}")
print("RESULT:", "FAIL" if bad else "PASS"); sys.exit(1 if bad else 0)
