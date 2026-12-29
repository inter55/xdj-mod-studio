#!/usr/bin/env python3
"""buildup_e2e.py [0..5] [BARS] -- EMULATOR, real audio chip: the BUILD UP screen
(tools/touchfx/bu.c). Its tab opens it, a build and a length are picked, START:
the effect moves with the track and lets go exactly on a bar line, BARS bars on;
the beats are counted down; TOUCH FX's own settings come back; a touch stops it."""
import sys
SEL = int(sys.argv[1]) if len(sys.argv) > 1 else 1
BARS = int(sys.argv[2]) if len(sys.argv) > 2 else 2
src = open("tools/touchfx_rollbig_e2e.py").read()
exec(src[:src.index("PP.install(mem) if")])                   # noqa: S102  (machine, engine, helpers)
from ghosttap_emu import fb_png                                 # noqa: E402
PP.install(mem) if not FLASHED else None
s = TF.install(mem) if not FLASHED else TF.syms(); v = lambda n: mem.r32(s[n])      # noqa: E731
if not FLASHED: mem.w32(s["tfx_engine"], 2); mem.w16(0x08D36B3A, 0x0009)
NAME, EFF = ("sweep", "roll", "riser", "chop", "echo", "wash"), (0, 6, 5, 2, 3, 7)
for _ in range(3):
    if mem.r32(PP.MODEW) == 7: break
    run(3e6, (705, 37)); run(8e6)
shot = lambda n: fb_png(m, f"screenshots/touchfx/bu_{n}.png")    # noqa: E731
shot("tabs")
run(8e6, (62, 224)); run(16e6); chk("its tab opens BUILD UP", v("tfx_mode") == 2 and v("bu_head") == 0x31505542)
run(8e6, (116 + 84 * SEL + 40, 262)); run(12e6)
li = (2, 4, 8, 16).index(BARS); run(8e6, (642 + (li & 1) * 72 + 34, 103 + (li >> 1) * 34)); run(12e6)
chk(f"{NAME[SEL]}, {BARS} bars picked", v("bu_sel") == SEL and v("bu_len") == li and not v("tfx_auto"))
run(16e6); shot(f"{SEL}_ready")
idle, pos = mem.r32(TF.KEYWORD), lambda: mem.r32(0x0C0E6D20)
keep = [v(f"tfx_{k}") for k in ("eff", "x", "y", "on", "depth")]
n = mem.r32(0x0BA3C05C); T = [(mem.r32(0x0BA3C060 + 8 * i), mem.r32(0x0BA3C064 + 8 * i)) for i in range(n)]
run(6e6, (712, 230)); p0 = pos(); chk("START", v("tfx_auto") == 1 and v("tfx_eff") == EFF[SEL])
seen, words, lefts, half = [], set(), [], 0
for i in range(9000):
    run(2e6)
    if not v("tfx_auto"): break
    seen.append((v("tfx_x"), v("tfx_y"))); words.add(mem.r32(TF.KEYWORD)); a = v("bu_left")
    if not lefts or lefts[-1] != a: lefts.append(a)
    if not half and a <= v("bu_total") // 3: half = 1; run(8e6); shot(f"{SEL}_run")
end = pos(); near = min(T, key=lambda q: abs(q[0] - end)); beats = sum(p0 < q[0] <= near[0] for q in T)
chk(f"the drop: {end} ms, bar line {near} ({end - near[0]:+d} ms), {beats} beats after START", near[1] == 1 and -5 <= end - near[0] < 60 and 4 * BARS - 4 <= beats <= 4 * BARS + 1 and v("bu_drops") == 1)
chk(f"counted down {lefts[:3]} .. {lefts[-3:]}", lefts == list(range(lefts[0], 0, -1)))
chk(f"it moves: {seen[0]} -> {seen[-1]}, {len(words)} words", len(words) > 3 and seen[0] != seen[-1])
run(6e6); shot(f"{SEL}_drop"); run(4e7)
chk(f"the effect is gone, TOUCH FX as it was: word {mem.r32(TF.KEYWORD):#x}", mem.r32(TF.KEYWORD) == idle and [v(f"tfx_{k}") for k in ("eff", "x", "y", "on", "depth")] == keep)
f0 = v("tfx_full"); run(1e8); chk(f"no needless repaints ({v('tfx_full') - f0})", v("tfx_full") - f0 <= 1)
run(6e6, (712, 230)); run(2e7); a = v("tfx_auto"); run(8e6, (300, 150)); run(1e7)
chk("started again, a touch stops it", a == 1 and not v("tfx_auto") and mem.r32(TF.KEYWORD) == idle and v("bu_drops") == 1)
run(6e6, (712, 230)); run(2e7); run(8e6, (62, 224)); run(16e6)
chk("its tab closes it and ends a running one", v("tfx_mode") == 0 and not v("tfx_auto") and mem.r32(TF.KEYWORD) == idle); shot("closed")
run(8e6, TF.TAB); run(16e6); chk("TOUCH FX opens beside it", v("tfx_mode") == 1)
run(8e6, (62, 224)); run(16e6); chk("and changes over", v("tfx_mode") == 2)
chk(f"audio chip fine ({d.error})", d.error is None)
print("RESULT:", "FAIL" if bad else "PASS"); sys.exit(bool(bad))
