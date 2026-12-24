#!/usr/bin/env python3
"""memwatch_test.py SNAP [RANGE] [WANT] -- EMULATOR ONLY: run the memory watch
(tools/memwatch) inside a playing machine and print memwatch.py's verdict.
WANT = UNUSED / "IN USE" / "NOT YET": exit 0 when the verdict starts with it.
SECS (default 50) = wall time; NOWATCH=1 = same run without the watch (speed
reference: the chip's block counter)."""
import os
import struct
import sys
import time
sys.path[:0] = [".", "tools"]
os.environ["XDJ_DECK_SOUND"] = "0"
from emu.machine import Machine          # noqa: E402
import memwatch as MW                    # noqa: E402

snap = sys.argv[1]
rng = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0xC1F40000
want = sys.argv[3] if len(sys.argv) > 3 else ""
s = MW.syms()
m = Machine.load(snap, core="c")
mem, d = m.mem, m.mem.dev.dspemu
rd = lambda a: mem.r32(a)
on = os.environ.get("NOWATCH") != "1"
if on:
    img = open(MW.OUT + "/mw.bin", "rb").read()
    for i, b in enumerate(img):
        mem.w8(s["mw_entry"] + i, b)
    mem.w32(s["mw_prev"], rd(MW.HOOK))
    mem.w32(s["mw_base"], rng)
    mem.w32(s["mw_flag"], 0x4D575331)
    mem.w32(MW.HOOK, s["mw_entry"])
    if hasattr(m.cpu, "flush_icache"):
        m.cpu.flush_icache()
b0, steps, t = d.bus.read(0x11837CCC, 4), 0, time.time()
LIM = int(os.environ.get("STEPS", "0"))
while (steps < LIM) if LIM else (time.time() - t < float(os.environ.get("SECS", "50"))):
    m.run(20_000_000)
    steps += 20
b1 = d.bus.read(0x11837CCC, 4)
print(f"{snap} {rng:08x}: {steps}M steps, chip blocks {b0} -> {b1}, chip state {d.bus.read(0x11837BF8, 4)}, "
      f"error {getattr(d, 'err', None)}")
if on:
    n = MW.NP + 2
    cnt = bytes(mem.r8(s["mw_cnt"] + i) for i in range(n))
    kind = bytes(mem.r8(s["mw_kind"] + i) for i in range(n))
    p = rd(s["mw_pass"])
    code, text = MW.verdict(p, cnt, kind, rd(s["mw_changes"]))
    print(f"  readings {p}, screens {rd(s['mw_frames'])}, busy {rd(s['mw_busy'])}, buffer changed {cnt[MW.NP]}, "
          f"program changed {cnt[MW.NP + 1]}, area pages changed {sum(1 for x in cnt[:MW.NP] if x)}")
    print("  RESULT:", text)
    if want:
        ok = text.startswith(want)
        print("  TEST", "PASS" if ok else "FAIL")
        sys.exit(not ok)
