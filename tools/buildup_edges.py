#!/usr/bin/env python3
"""buildup_edges.py loop4|loopbar|pause|end|stopped|nogrid|modsoff -- EMULATOR, real audio
chip: BUILD UP when things are not ideal. A loop running: the drop still comes after
the same time HEARD, on a beat. Paused, unloaded, MODS OFF: it lets go of the sound.
Too close to the end / nothing playing: it says so and does nothing."""
import sys
CASE = sys.argv[1]
src = open("tools/buildup_e2e.py").read()
sys.argv = [sys.argv[0], "1", "2"]
pre, post = src[:src.index('shot("tabs")')], src[src.index('run(8e6, (62, 224))'):src.index('run(6e6, (712, 230)); p0 = pos()')]
exec(pre)                                                        # noqa: S102
if CASE == "loop4": run(8e6, (369 + 40, 180)); run(4e8)            # the deck's own 4-beat loop, round at least once
if CASE == "loopbar": run(8e6, (201 + 40, 180)); run(2e8)         # 1 beat
exec(post)                                                       # noqa: S102
ON = lambda: v("tfx_auto")                                       # noqa: E731
START = (712, 230)
if CASE.startswith("loop"):
    a, heard, back, last = [], 0, 0, pos()
    run(6e6, START); chk("START over a loop", ON() == 1); last = pos(); tot = v("bu_total"); lefts = []
    for _ in range(6000):
        run(2e6); p = pos()
        if p < last - 60: back += 1
        else: heard += p - last
        last = p
        if not lefts or lefts[-1] != v("bu_left"): lefts.append(v("bu_left"))
        if not ON(): break
    beat = 60000 / 126.05
    near = min(abs(q[0] - pos()) for q in T)
    chk(f"dropped after {heard / beat:.2f} beats heard ({tot} promised), {back} times round, {near} ms off a beat", v("bu_drops") == 1 and back >= 1 and tot - 1.2 < heard / beat + .02 * back <= tot + .6 and (near < 70 or beat - near < 70))
    chk(f"counts down only: {lefts}", all(x > y for x, y in zip(lefts, lefts[1:]) if y))
elif CASE == "pause":
    run(6e6, START); chk("START", ON() == 1); run(6e7)
    mem.dev.panel_frame = panl.build_frame(keys=["PlayPause"]); c.run(limit=5_000_000); run(9e8)
    chk(f"paused: the effect lets go (word {mem.r32(TF.KEYWORD):#x})", not ON() and mem.r32(TF.KEYWORD) == idle and v("bu_drops") == 0)
    run(6e6, START); run(1e7); chk("START while paused says why", not ON() and v("bu_msg") == 1); shot("msg_paused")
elif CASE == "end":
    run(8e6, (642 + 72 + 34, 103 + 34)); run(12e6)                  # 16 bars
    mem.w32(0x0BA3C05C, sum(q[0] < pos() for q in T) + 40)
    run(6e6, START); run(1e7); chk("40 beats left, 16 bars asked: says too close", not ON() and v("bu_msg") == 2); shot("msg_end")
    run(6e8); chk("the message goes away", v("bu_msg") == 0)
elif CASE == "nogrid":
    mem.w32(0x0BA3C05C, 0); run(6e6, START); chk("no beat grid: runs on time alone", ON() == 1 and v("bu_total") == 8)
    p0 = pos()
    for _ in range(4000):
        run(2e6)
        if not ON(): break
    chk(f"and ends after {pos() - p0} ms", v("bu_drops") == 1 and abs(pos() - p0 - 8 * 60000 / 126.05) < 60)
elif CASE == "modsoff":
    run(6e6, START); chk("START", ON() == 1); mem.w8(PP.MSOFF if hasattr(PP, "MSOFF") else __import__("mysettings").MSOFF, 1); run(6e7)
    chk(f"MODS OFF: gone (word {mem.r32(TF.KEYWORD):#x})", not ON())
chk(f"audio chip fine ({d.error})", d.error is None)
print("RESULT:", "FAIL" if bad else "PASS"); sys.exit(bool(bad))
