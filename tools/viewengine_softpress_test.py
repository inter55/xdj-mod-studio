#!/usr/bin/env python3
"""viewengine_softpress_test.py [LOOK] -- soft / slow presses on the PERFORM pads of a
look, as a real touch panel reports them: the first readings land beside the pad or
far off, then settle (GitHub #22: "sometimes it doesn't recognise the jumps").
Each must give exactly one beat jump and leave the size page alone; a real swipe
still turns the page, a press that stays beside the pads does nothing."""
import ctypes, os, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine              # noqa: E402
from emu import panl, fastcpu                # noqa: E402
import cdjview, viewstyles as VS, emuinst, repro_freeze as RF, perform_pads as P   # noqa: E402,E401
look = sys.argv[1] if len(sys.argv) > 1 else "3000"; bad = []
m = Machine.load("cache/user_icbto_playing.pkl"); mem = m.mem
run = lambda n: m.cpu.run(limit=int(n))      # noqa: E731
RF.install(m, {"core", "pads", "hc", "stems", "touchfx"}); emuinst.install(mem, look); run(60e6)
MS = 474e3                                   # steps per ms of music (2.11 s per 1e9)
MSW = 0x0B704A80                             # the deck's 1 ms clock (runs fast in the emulator)


def press(path, hold=250, after=250):        # path: [(x, y, ms)...], the last point is held
    for x, y, t in path: mem.dev.panel_frame = panl.build_frame(touch=(x, y)); run(t * MS)
    run(hold * MS); mem.dev.panel_frame = panl.build_frame(); run(after * MS)


mid = lambda r: ((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)   # noqa: E731
L, R = VS.layout(look), VS.layout(look, True)
it = {(r["k"], r["idx"]): r["box"] for r in R.rec if r["kind"] == "item"}
c0 = mem.r32(MSW); run(100 * MS); print("deck clock runs", (mem.r32(MSW) - c0) / 100, "x")
press([(*mid(L.have["perform"]), 30)], 30, 350)
press([(*mid(it[(cdjview.K_TAB, 3)]), 30)], 30, 350)
lib = fastcpu.load_lib(); lib.core_watch_hits.restype = ctypes.c_uint64
lib.core_set_watch(1, (ctypes.c_uint32 * 1)(0x08D4318E)); H = lambda: int(lib.core_watch_hits(0))   # noqa: E731
b = it[(cdjview.K_JUMP, 3)]; x, y = mid(b)
boxes = [r["box"] for r in R.rec if r["kind"] == "item"] + list(R.have.values())


def free(cands):                             # a spot on nothing (pads take 3 px around them)
    for px, py in cands:
        if 2 < px < 798 and all(not (q[0] - 4 <= px <= q[2] + 4 and q[1] - 4 <= py <= q[3] + 4) for q in boxes): return px, py


gap = free([(x, b[1] - d) for d in range(4, 16)] + [(x, b[3] + d) for d in range(4, 16)] + [(q, y) for d in range(4, 16) for q in (b[2] + d, b[0] - d)])
assert gap, "no empty spot near the pad"
CASES = [("clean press", [(x, y, 20)], 1, 0),
         (f"first reading beside the pad {gap}, pad {b}", [(*gap, 4), (x, y, 20)], 1, 0),
         ("the finger takes 30 ms to get there", [(*gap, 30), (x, y, 20)], 1, 0),
         ("first reading 60 px off, on the pad", [(b[0] + 4, y, 2), (b[0] + 64, y, 20)], 1, 0),
         ("slow swipe to the left", [(x, y, 40)] + [(x - 10 * i, y, 8) for i in range(1, 9)], 0, 1),
         ("stays beside the pads", [(*gap, 40)], 0, 0)]
for t, path, jumps, page in CASES:
    assert mem.r8(P.PST + 2) == 1, 'BEAT JUMP tab left'; mem.w8(P.PST + 1, 0); run(20 * MS); h = H(); press(path); j, pg = H() - h, mem.r8(P.PST + 1)
    ok = (j, pg) == (jumps, page); print("ok " if ok else "BAD", f"{look} {t}: {j} jump(s), page {pg}", flush=True)
    if not ok: bad.append(t)
print("RESULT:", "PASS" if not bad else f"FAIL {bad}"); sys.exit(bool(bad))
