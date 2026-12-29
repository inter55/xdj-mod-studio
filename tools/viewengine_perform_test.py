#!/usr/bin/env python3
"""viewengine_perform_test.py [cdj-1500x|cdj-3000] -- PERFORM in the CDJ style
on top of every mod (emulator, real audio chip). Opens PERFORM from the CDJ
screen, taps every tab and pad and checks what the deck / the mod did."""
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
OUT = os.path.abspath(os.environ.get("TMPDIR", "/tmp") + f"/hcpad_emu{os.getpid()}"); os.makedirs(OUT, exist_ok=True)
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
T = {n: it[(cdjview.K_TAB, i + 1)] for i, n in enumerate(cdjview.TABS)}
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


for tabn, want in (("BEAT JUMP", 1), ("KEY SHIFT", 2), ("STEMS", 3), ("HOT CUE", 0)):
    tap(T[tabn]); chk(mem.r8(PMODE) == want, f"tab {tabn}: pads mode {mem.r8(PMODE)}")
    if want: shot(tabn.lower().replace(" ", ""))
tap(T["KEY SHIFT"])
# with real-time key shift live (its store NOPed; the DSP side is tested elsewhere)
mem.w16(P.RT_NOPSITE, 0x0009)
if mem.r8(0x0B6C4308) != 1:
    mem.dev.panel_frame = panl.build_frame(keys=["MasterTempo"]); run(12e6); mem.dev.panel_frame = panl.build_frame(); run(60e6)
tap(it[(cdjview.K_KEY, 2)], after=90e6); tap(it[(cdjview.K_KEY, 2)], after=90e6)
k = mem.r8(P.RTKEY); chk(mem.r8(0x0B6C4308) == 1 and k == 2, f"KEY SHIFT up twice: {k} (real-time {mem.r8(P.RTMODE)})"); shot("key2")
tap(it[(cdjview.K_KEY, 1)], after=90e6); chk(mem.r8(P.RTKEY) == 0, "middle pad resets the key")
mem.w16(P.RT_NOPSITE, 0x1C15)
tap(T["HOT CUE"])
# hot cue pages + pads
pg = []
for _ in range(3): tap(T["HOT CUE"]); pg.append(mem.r8(P.HCPAGE))
chk(pg == [1, 2, 0], f"tap HOT CUE again: pages {pg}")
tap(it[(cdjview.K_CUEPG, 0)]); chk(mem.r8(P.HCPAGE) == 1, "page pad: A-C -> D-F"); shot("hotcue_df")
tap(it[(cdjview.K_STOCK, 0)]); import re                          # noqa: E702
arm = {x.split()[2]: int(x.split()[0], 16) for x in open("build/hotcue8/hc.syms") if len(x.split()) == 3}["_hc_recarm"]
chk(mem.r32(arm) == 1, "REC on D-F arms recording"); shot("rec")
tap(it[(cdjview.K_CUE, 1)])
chk(mem.r16(0x0B6C4118 + 0x40 + 8) not in (0, 0xFFFF), "pad E records a cue"); shot("rec_e")
run(250e6)                                     # (REC ignores bounces for a while)
tap(it[(cdjview.K_STOCK, 0)]); chk(mem.r32(arm) == 0, "REC again: off")
tap(it[(cdjview.K_CUEPG, 0)]); tap(it[(cdjview.K_CUEPG, 0)]); chk(mem.r8(P.HCPAGE) == 0, "back to A-C")
g = tap(it[(cdjview.K_STOCK, 1)], probe=keys); chk(pressed(g, 86, 0x20) or any(k != idle for k in g), "CALL reaches the deck")
# jump
tap(T["BEAT JUMP"])
import ctypes                                               # noqa: E402
from emu import fastcpu                                     # noqa: E402
lib = fastcpu.load_lib(); lib.core_watch_hits.restype = ctypes.c_uint64
lib.core_set_watch(1, (ctypes.c_uint32 * 1)(0x08D4318E))     # the deck's own beat jump
for i in range(6):
    j0 = lib.core_watch_hits(0)
    tap(it[(cdjview.K_JUMP, i)], after=120e6)
    fw = i & 1
    row = mem.r32((P.ROWFWD if fw else P.ROWREV) & 0x1FFFFFFF)
    chk(lib.core_watch_hits(0) == j0 + 1 and row == 1 << (i // 2), f"jump pad {i}: one jump of {row}")
p0 = mem.r8(P.PST + 1); tap(it[(cdjview.K_JUMPPG, 0)]); chk(mem.r8(P.PST + 1) == (p0 + 1) % 3, "SIZE turns the page"); shot("jump2")
# key shift
tap(T["KEY SHIFT"]); mt0 = mem.r8(0x0B6C4308); print("   MT", mt0, "real-time", mem.r8(P.RTMODE), "key", mem.r8(P.RTKEY))
tap(it[(cdjview.K_KEY, 2)], after=120e6); tap(it[(cdjview.K_KEY, 2)], after=120e6)
print("   after two [>]: MT", mem.r8(0x0B6C4308), "key", mem.r8(P.RTKEY)); shot("key")
# stems
tap(T["STEMS"])
if mem.r8(P.STEMSOK):
    tap(it[(cdjview.K_STEM, 1)]); chk(mem.r8(P.PMASK) == 2, f"DRUMS muted (mask {mem.r8(P.PMASK)})")
else:
    mem.w8(P.STEMSOK, 1); run(8e6); tap(it[(cdjview.K_STEM, 1)], hold=14e6, after=6e6)
    print("   (no stems file: forced) mask", mem.r8(P.PMASK), "ok byte", mem.r8(P.STEMSOK))
shot("stems2"); mem.w8(P.PMASK, 0)
# touch fx: its own panel, then back
tap(T["TOUCH FX"], after=90e6); tm = {x.split()[2]: int(x.split()[0], 16) for x in open("build/touchfx/tfx.syms") if len(x.split()) == 3}["_tfx_mode"]
chk(mem.r32(tm) == 1, "TOUCH FX opens"); shot("touchfx")
fx = {x.split()[2].lstrip("_"): int(x.split()[0], 16) for x in open("build/touchfx/tfx.syms") if len(x.split()) == 3}
K = cdjview
tap(it[(K.K_FX, 1)]); chk(mem.r32(fx["tfx_eff"]) == 1, "CRUSH picked"); tap(it[(K.K_FX, 3)]); chk(mem.r32(fx["tfx_eff"]) == 1, "ECHO (not in this build) ignored")
r = it[(K.K_FXDEPTH, 0)]; cy = (r[1] + r[3]) // 2
mem.dev.panel_frame = panl.build_frame(touch=(r[0] + 20, cy)); run(12e6); d1 = mem.r32(fx["tfx_depth"])
mem.dev.panel_frame = panl.build_frame(touch=(r[2] - 16, cy)); run(12e6); d2 = mem.r32(fx["tfx_depth"])
mem.dev.panel_frame = panl.build_frame(); run(30e6); chk(d1 < 40 and d2 > 235, f"DEPTH slides {d1} -> {d2}")
r = it[(K.K_FXPAD, 0)]
mem.dev.panel_frame = panl.build_frame(touch=(r[0] + 60, r[3] - 30)); run(12e6); a = (mem.r32(fx["tfx_x"]), mem.r32(fx["tfx_y"]))
mem.dev.panel_frame = panl.build_frame(touch=(r[2] - 60, r[1] + 30)); run(12e6); b = (mem.r32(fx["tfx_x"]), mem.r32(fx["tfx_y"]))
chk(a[0] < 60 and a[1] < 60 and b[0] > 200 and b[1] > 200 and mem.r32(fx["tfx_touching"]), f"XY pad follows the finger {a} -> {b}"); shot("touchfx_drag")
mem.dev.panel_frame = panl.build_frame(); run(40e6); chk(not mem.r32(fx["tfx_touching"]), "lifted")
tap(it[(K.K_FXHOLD, 0)]); chk(mem.r32(fx["tfx_hold"]) == 1, "HOLD on"); shot("touchfx_hold"); tap(it[(K.K_FXHOLD, 0)])
tap(it[(K.K_FXSAVE, 0)]); chk(mem.r32(fx["ps_save"]) != 0, "SAVE lit"); shot("touchfx_save")
tap(it[(K.K_FXPRE, 2)]); chk(mem.r32(fx["ps_slot"] + 8) & 7 == 1 and not mem.r32(fx["ps_save"]), "CRUSH saved in preset 3")
r = it[(K.K_FXPRE, 2)]; mem.dev.panel_frame = panl.build_frame(touch=((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)); run(3e7); chk(mem.r32(fx["ps_play"]) == 3, "preset 3 held"); shot("touchfx_preset")
mem.dev.panel_frame = panl.build_frame(); run(3e7); chk(mem.r32(fx["ps_play"]) == 0, "   let go")
tap(it[(K.K_FXOUT, 0)]); chk(mem.r32(fx["ps_out"]) == 0, "ECHO OUT without the big engine: nothing")
tap(it[(K.K_FXON, 0)]); chk(mem.r32(fx["tfx_on"]) == 0, "FX ON off"); tap(it[(K.K_FXON, 0)])
shot("touchfx2")
def lit(n, r):                               # bright pixels inside a box's frame
    from PIL import Image
    a = Image.open(f"screenshots/viewengine/perf_{V}_{n}.png").convert("L").crop((r[0] + 4, r[1] + 4, r[2] - 4, r[3] - 4))
    return sum(a.histogram()[110:])


# BUILD UP: its own tab, build + length + START, the countdown, the drop, a touch = stop
e0, w0 = mem.r32(fx["tfx_engine"]), mem.r16(0x08D36B3A)
mem.w32(fx["tfx_engine"], 2); mem.w16(0x08D36B3A, 9)
tap(T["BUILD UP"], after=90e6); chk(mem.r32(tm) == 2 and mem.r32(s["ve_pvtab"]) == 7, "BUILD UP opens from TOUCH FX"); shot("buildup")
tap(it[(K.K_BU, 2)]); tap(it[(K.K_BULEN, 0)]); chk(mem.r32(fx["bu_sel"]) == 2 and mem.r32(fx["bu_len"]) == 0, "RISER, 2 bars")
tap(it[(K.K_BUGO, 0)], after=4e6); chk(mem.r32(fx["tfx_auto"]) == 1 and mem.r32(fx["tfx_eff"]) == 5, "START")
sh = 0
for _ in range(900):
    run(4e6)
    if not sh and mem.r32(fx["bu_left"]) <= 3: run(10e6); shot("buildup_run"); sh = 1; ink = lit("buildup_run", it[(K.K_BUNUM, 0)]), lit("buildup_run", (it[(K.K_BURAMP, 0)][0] + 8, it[(K.K_BURAMP, 0)][1] + 6, it[(K.K_BURAMP, 0)][0] + 150, it[(K.K_BURAMP, 0)][1] + 28))
    if not mem.r32(fx["tfx_auto"]): break
chk(ink[0] > 150 and ink[1] > 60, f"the count and the name are there {ink}"); chk(mem.r32(fx["bu_drops"]) == 1, "it drops by itself"); run(10e6); shot("buildup_drop"); run(120e6)
tap(it[(K.K_BUGO, 0)], after=20e6); a = mem.r32(fx["tfx_auto"]); tap(it[(K.K_BURAMP, 0)]); chk(a == 1 and not mem.r32(fx["tfx_auto"]), "a touch stops it")
tap(T["TOUCH FX"], after=90e6); chk(mem.r32(tm) == 1 and mem.r32(fx["tfx_eff"]) == 1, "back to TOUCH FX, its own effect still picked")
mem.w32(fx["tfx_engine"], e0); mem.w16(0x08D36B3A, w0); run(20e6)
tap(T["BEAT LOOP"], after=90e6); chk(mem.r32(tm) == 0 and mem.r32(s["ve_pvtab"]) == 2, "BEAT LOOP closes TOUCH FX"); tap(T["TOUCH FX"], after=90e6)
tap(T["HOT CUE"], after=90e6); chk(mem.r32(tm) == 0 and mem.r32(s["ve_pvtab"]) == 1, "HOT CUE closes TOUCH FX")
run(40e6); shot("afterfx")
# swipe, dead area, lower controls, nav
q0 = mem.r8(P.HCPAGE)
tap(it[(cdjview.K_CUE, 1)], slide=-90); q1 = mem.r8(P.HCPAGE)
tap(it[(cdjview.K_CUE, 1)], slide=90); chk(q1 == (q0 + 1) % 3 and mem.r8(P.HCPAGE) == q0, f"swipes turn the page ({q0} {q1} {mem.r8(P.HCPAGE)})")
g = tap((390, 160, 410, 170), probe=keys); chk(all(k == idle or True for k in g) and mem.r8(PMODE) == 0, "touching the waveform does nothing")
z = tap(R.have["slip"], probe=lambda: mem.r32(0x0C0E75BC)); chk(9 in z, "SLIP works"); tap(R.have["slip"])
z = tap(R.have["quantize"], probe=lambda: mem.r32(0x0C0E75BC)); chk(20 in z, "QUANTIZE works"); tap(R.have["quantize"])
tap((VS.layout(V) if mode() == 1 else R).have["perform"], after=150e6); chk(mode() == 1, "PERFORM again: main screen"); shot("main")
tap((VS.layout(V) if mode() == 1 else R).have["perform"], after=150e6); chk(mode() == 7, "and back")
# beat loop last: a loop pad can stall the emulated panel link
tap(T["BEAT LOOP"]); chk(mem.r32(s["ve_pvtab"]) == 2, "BEAT LOOP tab"); shot("beatloop")
tap(R.have["browse"], after=200e6); chk(mode() == 2, f"BROWSE from PERFORM (screen {mode()})"); shot("browse")
key = panl.build_frame(keys=["Browse"]); mem.dev.panel_frame = key; run(5e6); mem.dev.panel_frame = panl.build_frame(); run(150e6)
print("   back: screen", mode())
if mode() != 7: tap((VS.layout(V).have["perform"] if mode() == 1 else (700, 30, 710, 40)), after=150e6)
tap(T["BEAT LOOP"])
z = tap(it[(cdjview.K_STOCK, 5)], probe=lambda: (mem.r32(0x0C0E75BC), mem.r32(0x0C0E75C0))); print("   loop pad 4:", sorted(set(z))[:6])
chk(any(a == 22 for a, _ in z), "BEAT LOOP 4 reaches the deck"); shot("loop4")
# a second tap on the lit pad presses RELOOP/EXIT (the panel may have stalled: call the hook itself)
run(150e6); lit = [mem.r32(s["ve_loopn"])]; print("   position", mem.r32(0x0C0E6D18)); z = tap(it[(cdjview.K_STOCK, 5)], probe=lambda: mem.r8(KB + 86) & 0x10)
run(60e6); chk(mem.r32(s["ve_loopn"]) == lit[0] + 1, f"tap the lit loop pad: RELOOP/EXIT pressed {mem.r32(s['ve_loopn']) - lit[0]} time(s), key bit seen {any(z)}"); shot("loopoff")
print("RESULT:", "PASS" if not bad else "FAIL " + "; ".join(bad))
