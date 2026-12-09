#!/usr/bin/env python3
"""tweaks_qbv_emu.py -- EMULATOR, real audio chip: QUANTIZE BEAT VALUE in a
live deck (Get Lucky, analysed, real audio chip). Hot cue A (put at 30 s) with QUANTIZE
on: 1 BEAT stays stock; 1/4 and 1/8 BEAT go through tw_qconv at a known
site with a sub-beat target (tw_calls[1] > 0), the deck still lands on the
cue and keeps playing.

    .venv/bin/python tools/tweaks_qbv_emu.py [FIXTURE]
"""
import os
import sys

sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
import perform_pads as PP                # noqa: E402
import mysettings as MS                  # noqa: E402
import hotcue8_test as T                 # noqa: E402
import tweaks as TW                      # noqa: E402

FIX = sys.argv[1] if len(sys.argv) > 1 else "cache/emu_dsp_playing7.pkl"
POS = 0x0C0E6D18
QSTATE = 0x0C0E6B5C                      # GUI quantize state: 1/2 = on
ROW = 264


SLOTS, MODELS, PADST, PADUSED = 0x0B6C4118, (0x0BA28800, 0x0BA2A52C), 0x0B6C3C78, 0x0B6C3C68


def put_cue(mem, k, ms):
    """a hot cue on pad k the way the deck holds one (slot + both pad models,
    pad 'load on press'); same layout tools/hotcue8 writes"""
    s = SLOTS + 0x40 * k
    mem.w16(s + 0x08, 4); mem.w16(s + 0x0A, k + 1)
    mem.w32(s + 0x0C, ms); mem.w32(s + 0x10, 0xFFFFFFFF); mem.w32(s + 0x14, ms * 150 // 1000)
    for b in MODELS:
        e = b + 0x38 * k
        mem.w16(e, 4); mem.w16(e + 2, k + 1)
        mem.w32(e + 4, ms); mem.w32(e + 8, 0xFFFFFFFF); mem.w32(e + 0x0C, ms * 150 // 1000)
    mem.w32(PADST + 4 * k, 3); mem.w32(PADUSED + 4 * k, 0)


def press_cue(m, mem, dev, s, k, x):
    """tap hot cue pad k; return (tw_calls delta, seconds of deck time from the
    press to the jump, landed position in s, cue time in s)"""
    run = lambda n: m.cpu.run(limit=n)                # noqa: E731
    cue = mem.r32(0x0B6C4118 + 0x40 * k + 0x0C) / 1000.0
    c0 = [mem.r32(s["tw_calls"] + 4 * i) for i in range(4)]
    p_prev = mem.r32(POS)
    dev.panel_frame = panl.build_frame(touch=(x, ROW))
    waited, landed = None, None
    for i in range(60):                               # 60 x 2M steps
        run(2_000_000)
        if i == 12:
            dev.panel_frame = panl.build_frame()
        p = mem.r32(POS)
        if abs(p / 150.0 - cue) < 0.12 and abs(p_prev / 150.0 - cue) > 0.3:
            waited, landed = (p_prev / 150.0), p / 150.0
            break
        p_prev = p
    dev.panel_frame = panl.build_frame(); run(60_000_000)
    d = [mem.r32(s["tw_calls"] + 4 * i) - c0[i] for i in range(4)]
    return d, waited, landed, cue


def main():
    """Hot cue A (put at 30 s) with QUANTIZE on: 1 BEAT = stock (gated), 1/4 BEAT = the
    hook moves the quantize point to a quarter beat (tw_calls[1] > 0) and the
    deck still lands on the cue and keeps playing."""
    m = Machine.load(FIX)
    mem, dev = m.mem, m.mem.dev
    PP.install(mem)
    s = TW.install(mem)
    mem.w8(MS.MSOFF, 0)
    run = lambda n: m.cpu.run(limit=n)               # noqa: E731
    run(20_000_000)
    dev.panel_frame = panl.build_frame(touch=(709, 37)); run(40_000_000)
    dev.panel_frame = panl.build_frame(); run(200_000_000)
    if mem.r32(QSTATE) == 0:
        dev.panel_frame = panl.build_frame(touch=(676, 258)); run(40_000_000)
        dev.panel_frame = panl.build_frame(); run(60_000_000)
    print("quantize state:", mem.r32(QSTATE))
    ok = mem.r32(QSTATE) != 0
    for qv, want_moved in ((0, False), (2, True), (3, True)):
        mem.w32(s["tw_qv"], qv)
        put_cue(mem, 0, 30_000)
        d, from_s, at_s, cue = press_cue(m, mem, dev, s, 0, 159)
        hit = at_s is not None
        moved = d[1] > 0
        print(f"beat value {('1', '1/2', '1/4', '1/8')[qv]}: tw_calls {d} cue {cue:.3f} s "
              f"landed {at_s} (from {from_s})")
        ok &= hit and (moved == want_moved) and d[3] == 0
    p0 = mem.r32(POS); run(200_000_000); p1 = mem.r32(POS)
    print(f"still playing: position {p0} -> {p1}")
    ok &= p1 > p0
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
