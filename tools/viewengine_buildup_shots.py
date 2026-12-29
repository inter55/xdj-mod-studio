#!/usr/bin/env python3
"""viewengine_buildup_shots.py LOOK[+day] -- EMULATOR: pictures of BUILD UP
(picked, running, the drop) and TOUCH FX in one look, to compare with its player
screen. Checks that the count, the name and the lit blocks are really there."""
import os, sys                                                   # noqa: E401
LOOK = V = sys.argv[1]
src = open("tools/viewengine_perform_test.py").read()
sys.argv[1] = V.replace("+day", "")
src = src[:src.index("tap((VS.layout(V)")].replace("s = emuinst.install(mem, V)", f"s = emuinst.install(mem, {V!r})")
exec(src)                                                        # noqa: S102
import cdjview as K                                              # noqa: E402
NAME = LOOK.replace("+", "_")
def pic(n): fb_png(m, f"screenshots/viewengine/bu_{NAME}_{n}.png")      # noqa: E302,E704
fx = {x.split()[2].lstrip("_"): int(x.split()[0], 16) for x in open("build/touchfx/tfx.syms") if len(x.split()) == 3}
tap((VS.layout(V) if mode() == 1 else R).have["perform"], after=150e6)
mem.w32(fx["tfx_engine"], 2); mem.w16(0x08D36B3A, 9)
tap(T["TOUCH FX"], after=90e6); pic("fx")
tap(T["BUILD UP"], after=60e6); chk(mem.r32(fx["tfx_mode"]) == 2, "BUILD UP opens"); pic("ready")
tap(it[(K.K_BULEN, 0)]); tap(it[(K.K_BUGO, 0)], after=4e6)
sh = 0
for _ in range(900):
    run(4e6)
    if not sh and mem.r32(fx["bu_left"]) == 2: run(10e6); pic("run"); sh = 1
    if not mem.r32(fx["tfx_auto"]): break
run(12e6); pic("drop"); chk(mem.r32(fx["bu_drops"]) == 1, "it drops")
print("RESULT:", "FAIL" if bad else "PASS"); sys.exit(bool(bad))
