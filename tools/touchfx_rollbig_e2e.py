#!/usr/bin/env python3
"""touchfx_rollbig_e2e.py -- EMULATOR: TOUCH FX ROLL with the big engine, by touch only:
the track must run on underneath (user, 2026-12-23: "it should go over the track")."""
import os, sys                                                       # noqa: E401
sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
import numpy as np                       # noqa: E402
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
import perform_pads as PP, touchfx as TF, fx_big_emu as FB     # noqa: E402,E401
FLASHED = os.environ.get("FLASHED")                          # snapshot of a booted update file with a track playing: nothing is put in here
m = Machine.load(FLASHED or "cache/emu_fxbig_playing.pkl"); mem, c, d = m.mem, m.cpu, m.mem.dev.dspemu
bad = []


def chk(label, good):
    print(("  ok   " if good else "CHECK FAIL: ") + label, flush=True)
    if not good: bad.append(label)


def run(n, xy=None):
    mem.dev.panel_frame = panl.build_frame(touch=xy) if xy else panl.build_frame(); c.run(limit=int(n))


if not FLASHED:
    b = open("build/fxe/fxe.bin", "rb").read()                    # this build's engine, fresh state
    for i in range(0, len(b), 4): d._store(FB.TOP + i, int.from_bytes(b[i:i + 4].ljust(4, b"\0"), "little"))
    for a in range(FB.STATE, FB.STATE + 0x800, 4): d._store(a, 0)
    b = open("build/fxe/stub.bin", "rb").read()                    # both jumps: the addresses moved with the build
    for i in range(0, len(b), 4): d._store(FB.STUB + i, int.from_bytes(b[i:i + 4], "little"))
PP.install(mem) if not FLASHED else None
s = TF.install(mem) if not FLASHED else TF.syms(); v = lambda n: mem.r32(s[n])      # noqa: E731
if not FLASHED: mem.w32(s["tfx_engine"], 2); mem.w16(0x08D36B3A, 0x0009)      # both: what the engine installer does
for _ in range(3):
    if mem.r32(PP.MODEW) == 7: break
    run(3e6, (705, 37)); run(8e6)
run(8e6, TF.TAB); run(12e6); run(8e6, (TF.RX + TF.GB_W // 2, TF.GB_Y0 + 3 * TF.GB_DY + TF.GB_H // 2)); run(12e6)
chk("panel open, ROLL picked", v("tfx_mode") == 1 and v("tfx_eff") == 6)
MT = os.environ.get("MT", "1") == "1"                         # MT=0: the whole thing with MASTER TEMPO off (2026-12-28)
chk("the panel leaves MASTER TEMPO alone", mem.r8(0x0B6C4308) != 1)
if MT:
    mem.dev.panel_frame = panl.build_frame(keys=["MasterTempo"]); c.run(limit=5_000_000); run(60e6)
chk(f"MASTER TEMPO {'on' if MT else 'off'}", (mem.r8(0x0B6C4308) == 1) == MT)
bpm, pos = mem.r16(0x09D24692), lambda: mem.r32(0x0C0E6D18) / 150
idle = mem.r32(TF.KEYWORD)


def hold(n, xy=None):
    d.asp1.out.clear(); p = [pos()]
    for _ in range(n): run(2e7, xy); p.append(pos())
    return np.diff(p), np.array(d.asp1.out[::2], dtype="<u4").astype("<i4").astype(float) / 65536


base, _ = hold(10)
for col, name in ((0, "1/16"), (2, "1/4"), (4, "1"), (5, "2")):
    x = TF.PAD[0] + int((TF.PAD[2] - TF.PAD[0]) * (col + .5) / 6); L = 264600000 / bpm / 16 * 2 ** col
    st, au = hold(max(14, int(L / 44100 * 2.6 / base.mean())), (x, TF.PAD[1] + 12)); w = mem.r32(TF.KEYWORD)
    chk(f"{name} beat: word {w:#x} = {w >> 10 & 0xFFFF} frames (want {L:.0f})", w >> 26 == 0x2E and abs((w >> 10 & 0xFFFF) - L) < 1.01 and w >> 5 & 31 > 20)
    chk(f"   the track runs on: {st.mean() / base.mean():.2f} x its speed, never back", abs(st.mean() / base.mean() - 1) < .06 and st.min() > -.001)
    k = w >> 10 & 0xFFFF; e = au[int(.12 * 44100) + k:]
    if len(e) > k + 2000: chk(f"   the sound repeats: likeness {np.corrcoef(e[k:], e[:-k])[0, 1]:.3f}", np.corrcoef(e[k:], e[:-k])[0, 1] > .95)
    run(6e7); chk("   off after the lift", mem.r32(TF.KEYWORD) == idle and not mem.r32(0x0B6C3E48))
hold(3, (300, TF.PAD[3] - 15)); w = mem.r32(TF.KEYWORD); chk("low finger = darker", w >> 26 == 0x2E and w >> 5 & 31 < 6)
run(4e7); chk(f"audio chip fine ({d.error})", d.error is None)
print("RESULT:", "FAIL" if bad else "PASS"); sys.exit(bool(bad))
