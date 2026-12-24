#!/usr/bin/env python3
"""bj_wait_emu.py SNAPSHOT BEATS [stems] -- EMULATOR: one press on a BEAT JUMP pad;
how long until the whole jump has been made, and what the deck said it had room for."""
import os, sys
sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
import repro_freeze as RF, perform_pads as P, bjqueue as BJ      # noqa: E402,E401
m = Machine.load(sys.argv[1]); mem = m.mem; b = int(sys.argv[2]); run = lambda n: m.cpu.run(limit=int(n))   # noqa: E731
RF.install(m, {"core", "pads", "hc"} | ({"stems"} if sys.argv[3:] else set())); s = BJ.install(mem, emu=True)
MS, POS = 474e3, 0x0C0E6D18
rd = lambda a: m.mem.dev.dspemu.bus.read(a, 4)      # noqa: E731
run(20e6)


def tap(x, y): mem.dev.panel_frame = panl.build_frame(touch=(x, y)); run(60 * MS); mem.dev.panel_frame = panl.build_frame()


tap(709, 37); run(500 * MS); tap(P.TAB_X + P.TAB_W // 2, P.TAB_Y[1] + P.TAB_H // 2); run(300 * MS)
assert mem.r8(P.PST + 2) == 1
SZ = {1: (0, 0), 2: (0, 1), 4: (0, 2), 8: (1, 1), 16: (1, 2), 32: (2, 1), 64: (2, 2)}
def pick(n):
    pg, i = SZ[abs(n)]; mem.w8(P.PST + 1, pg); run(20e6); return P.ITEMS[2 * i + (n > 0)]


for _ in range(int(os.environ.get("AHEAD", "0"))):          # first further into the track, 32 beats at a time
    x = pick(32); tap(x[0] + x[1] // 2, P.HC_Y + 30); run(900 * MS)
x = pick(b); print(f"at {mem.r32(POS) / 150:.0f} s")
q = mem.r32(POS); run(1000 * MS); rate = (mem.r32(POS) - q) / 150; bpm = mem.r16(0x09D24692) / 100
print(f"speed {rate:.2f}, {bpm} BPM; {b} beats = {abs(b) * 60 / bpm:.1f} s; buffered {rd(0x11837CD0) / 75:.1f} s")
tap(x[0] + x[1] // 2, P.HC_Y + 30); p0 = mem.r32(POS)
if os.environ.get("TWICE"): run(300 * MS); tap(x[0] + x[1] // 2, P.HC_Y + 30); b *= 2
done = 0; last = None
for k in range(int(os.environ.get("SECS", "20")) * 5):
    run(200 * MS); p = mem.r32(POS); d = (p - p0) / 150 - .2 * rate; p0 = p
    if abs(d) > .5: done += d; print(f"  +{(k + 1) * .2:4.1f} s: jumped {d:+6.1f} s = {d * bpm / 60:+5.1f} beats", flush=True)
    v = (mem.r32(s["bj_avail"]), mem.r8(s["bj_refused"]), mem.r8(s["bj_landed"]), mem.r8(s["bj_dropped"]))
    if v != last: print(f"  +{(k + 1) * .2:4.1f} s: room for {v[0]} beats, refused {v[1]}, landed {v[2]}, given up {v[3]}; buffered {rd(0x11837CD0) / 75:.1f} s", flush=True); last = v
    if abs(done * bpm / 60 - b) < 1: break
print("RESULT:", "PASS" if abs(done * bpm / 60 - b) < 1 else "FAIL", f"{done * bpm / 60:+.1f} of {b:+} beats")
