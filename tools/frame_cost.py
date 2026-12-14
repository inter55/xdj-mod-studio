#!/usr/bin/env python3
"""frame_cost.py SNAP [mods] -- how long does one screen draw take?

gui_task draws, then waits until 50 ms (fps30: 32 ms) have passed since the
draw began, then for its flip. So 30 fps only shows if a draw fits in 33 ms.
Counts emulated CPU work between draw start (0x08D7908C) and draw end
(0x08D790AA), all tasks and interrupts included (= what the deck's clock
sees), with a 500 MHz CPU at 1 instruction per cycle: a LOWER bound, the
real chip also waits for memory.
"""
import ctypes, os, statistics, sys
sys.path[:0] = [".", "tools"]
from emu.machine import Machine
from emu import fastcpu
m = Machine.load(sys.argv[1]); c, mem = m.cpu, m.mem
if len(sys.argv) > 2:
    import repro_freeze as RF
    RF.install(m, set(sys.argv[2].split(",")))
lib = fastcpu.load_lib(); lib.core_watch_hits.restype = ctypes.c_uint64
A, B = int(os.environ.get("A", "0x08D79096"), 0), 0x08D790AC
lib.core_set_watch(2, (ctypes.c_uint32 * 2)(A, B))
h = [0, 0]; t0 = None; out = []; per = []; last = None
SL = 50_000
for _ in range(int(os.environ.get("N", "12000"))):
    c.run(limit=SL)
    n = [int(lib.core_watch_hits(i)) for i in (0, 1)]
    if n[0] != h[0]:
        if last is not None: per.append(c.steps - last)
        t0 = last = c.steps
    if n[1] != h[1] and t0 is not None: out.append(c.steps - t0)
    h = n
f = lambda v: f"median {statistics.median(v)/5e5:.1f} ms, max {max(v)/5e5:.1f} ms ({len(v)})" if v else "none"
print("mode", mem.r8(0x0B6C4264), "screen", mem.r32(0x0BA371D4))
print("draw:", f(out)); print("pass to pass:", f(per))
