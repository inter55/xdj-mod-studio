#!/usr/bin/env python3
"""bj_repeat_emu.py [FIXTURE] -- do repeated BEAT JUMP taps all jump?

GitHub report 2026-11-29: "64 works once each way, 32 three-four times,
16 a couple of times then one step every couple of seconds". Real audio
chip, user's library track playing; PERFORM > BEAT JUMP, then taps on the
same pad in a row. Each tap must move the play position by the jump size
(position word 0x0C0E6D18, 1/150 s) on top of normal playback.
"""
import os
import sys

sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
import perform_pads as PP                # noqa: E402
import mysettings as MS                  # noqa: E402

FIX = sys.argv[1] if len(sys.argv) > 1 else "cache/user_icbto_playing.pkl"
POS = 0x0C0E6D18
ROW = 264
BPM = float(os.environ.get("BPM", "128"))
GAP = int(os.environ.get("GAP", "120000000"))     # steps between taps


def main():
    m = Machine.load(FIX)
    mem, dev = m.mem, m.mem.dev
    PP.install(mem)
    mem.w8(MS.MSOFF, 0)
    run = lambda n: m.cpu.run(limit=n)          # noqa: E731
    pos = lambda: mem.r32(POS) / 150.0          # noqa: E731

    def tap(x, y, hold=30_000_000, after=GAP):
        dev.panel_frame = panl.build_frame(touch=(x, y)); run(hold)
        dev.panel_frame = panl.build_frame(); run(after)

    run(20_000_000)
    tap(709, 37, after=250_000_000)             # PERFORM
    tap(PP.TAB_X + PP.TAB_W // 2, PP.TAB_Y[1] + PP.TAB_H // 2, after=150_000_000)
    print("mode", mem.r8(PP.PST + 2), "page", mem.r8(PP.PST + 1), flush=True)
    # normal playback over one tap cycle (no jump)
    p0 = pos(); tap(760, 440); play = pos() - p0
    print(f"one tap cycle of plain play: {play:+.2f} s", flush=True)
    ok = True
    for page, item, beats, n in ((2, 1, 16, 6), (2, 0, -16, 6), (2, 3, 32, 4),
                                 (2, 2, -32, 4), (2, 5, 64, 1), (2, 4, -64, 1),
                                 (1, 3, 8, 4)):
        mem.w8(PP.PST + 1, page)
        run(20_000_000)
        x = PP.ITEMS[item][0] + PP.ITEMS[item][1] // 2
        want = beats * 60.0 / BPM
        got = []
        for _ in range(n):
            p0 = pos(); tap(x, ROW); d = pos() - p0 - play
            got.append(d)
        good = all(abs(g - want) < 0.6 for g in got)
        ok &= good
        print(f"{beats:+4d} beats (want {want:+6.2f} s): "
              + " ".join(f"{g:+6.2f}" for g in got) + ("  ok" if good else "  MISSED"),
              flush=True)
    print("RESULT:", "PASS" if ok else "FAIL", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
