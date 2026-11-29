#!/usr/bin/env python3
"""hotcue8_pagepause_test.py -- the "first press after paging pauses" report.

Reddit, 1.2: after changing hot cue page, the FIRST press of each pad pauses
the track and re-cues to the cue point; the second press plays normally.

What that pause is (measured here, real audio-chip program): a pad whose
state word is 3 makes the press LOAD the cue, and the load is a seek of the
player engine -- the audio chip goes 2 -> 1 (loading) -> 4 -> 2 and the
playhead sits on the cue for ~0.33 s. A pad at 1 ("loaded") plays at once,
the chip never leaves 2. The deck has no load that leaves playback alone
(its own load message 0x7DA moves playback even with no press and no queue),
so a cue whose audio the engine does not hold costs that pause once.

hc.c (KEEP A CACHED CUE) skips the reload when the engine already holds the
cue the page puts on the pad. This gate:

  1. CALL, press A twice                 first loads, second is instant
  2. page 2, press D twice               first loads (unavoidable), second instant
  3. page 1 and back to page 2, no press, press D
                                         instant (old build: loads again)
  4. page 1, press A                     loads (pad 1 holds D now) and lands on A
  5. page 2, press D                     loads (pad 1 holds A now) and lands on D
  6. page 2 pad 2 (E) twice, page 1, page 2, press E   instant on the revisit

    .venv/bin/python tools/hotcue8_pagepause_test.py [FIXTURE]
    HC_DIR=<dir with hc.bin + hc.syms>  test a saved build instead (A/B)

Default fixture: $TMPDIR/hc_rb_s0_loaded.pkl (tools/hotcue8_emu.py with
HC_LAYOUT=rekordbox; cues A..H at 5 + 8k s).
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

TMP = os.environ.get("TMPDIR", "/tmp")
FIX = sys.argv[1] if len(sys.argv) > 1 else next(
    (p for p in (os.path.join(TMP, "hc_s0", "hc_rb_s0_loaded.pkl"),
                 os.path.join(TMP, "hc_rb_s0_loaded.pkl")) if os.path.exists(p)),
    os.path.join(TMP, "hc_rb_s0_loaded.pkl"))
POS, PADST, DSPST = 0x0C0E6D18, 0x0B6C3C78, 0x11837BF8
ROW = 264
PADX = (159, 263, 367)


def load_build():
    d = os.environ.get("HC_DIR")
    if not d:
        return T.build()
    code = open(os.path.join(d, "hc.bin"), "rb").read()
    syms = {}
    for ln in open(os.path.join(d, "hc.syms")):
        a, _, n = ln.split()
        syms[n.lstrip("_")] = int(a, 16)
    return code, syms


def main():
    if not os.path.exists(FIX):
        print(f"SKIP: {FIX} missing -- HC_LAYOUT=rekordbox "
              ".venv/bin/python tools/hotcue8_emu.py")
        return 0
    code, syms = load_build()
    m = Machine.load(FIX)
    mem, dev = m.mem, m.mem.dev
    dsp = dev.dspemu
    if dsp is None:
        print("SKIP: fixture has no real audio chip")
        return 0
    PP.install(mem)
    T.install_hc(mem, code, syms)
    mem.w8(MS.MSOFF, 0)
    run = lambda n: m.cpu.run(limit=n)          # noqa: E731

    def tap(x, y, hold=150_000_000, after=150_000_000):
        dev.panel_frame = panl.build_frame(touch=(x, y)); run(hold)
        dev.panel_frame = panl.build_frame(); run(after)

    def page_tap():
        tab = (PP.TAB_X + PP.TAB_W // 2, PP.TAB_Y[0] + PP.TAB_H // 2)
        tap(*tab, hold=20_000_000, after=150_000_000)

    def goto(p):
        for _ in range(3):
            if mem.r8(PP.HCPAGE) == p:
                return
            page_tap()
        raise SystemExit(f"could not reach page {p}")

    ok = True

    def press(label, k, want_s, want_load):
        """press pad k; report whether the audio chip had to load (state 1/4)
        and where the playhead landed"""
        nonlocal ok
        st0 = mem.r32(PADST + 4 * k)
        if os.environ.get("PP_DEBUG"):
            print("   states", [mem.r32(PADST + 4 * i) for i in range(3)],
                  "used", [mem.r32(0x0B6C3C68 + 4 * i) for i in range(3)],
                  "eng", [(mem.r32(0x09D247A0 + p * 0x68), mem.r32(0x09D247C4 + p * 0x68)) for p in (1, 2, 3)],
                  "slots", [(mem.r16(0x0B6C4118 + i * 0x40 + 8), mem.r16(0x0B6C4118 + i * 0x40 + 10), mem.r32(0x0B6C4118 + i * 0x40 + 0x14)) for i in range(3)],
                  "blk", " ".join(f"{mem.r32(a):x}" for a in range(0x0B6C3C40, 0x0B6C3CA0, 4)),
                  "42c8..", [hex(mem.r32(a)) for a in (0x0B6C42C8, 0x0B6C42CC, 0x0B6C42D4, 0x0B6C42DC, 0x0B6C4264, 0x0BA14ADC, 0x0BA14AE0)],
                  "fast", mem.r32(syms["hc_fast"]) if "hc_fast" in syms else "-", flush=True)
        dev.panel_frame = panl.build_frame(touch=(PADX[k], ROW))
        loads, t_ok = 0, None
        tr = os.environ.get("PP_TRACE") and os.environ["PP_TRACE"] in label
        last = None
        for i in range(75 + (150 if tr else 0)):   # 150M steps in 2M slices
            if i == 75:
                dev.panel_frame = panl.build_frame()
            run(2_000_000)
            if tr:
                cur = ([mem.r32(PADST + 4 * j) for j in range(3)],
                       [mem.r32(0x0B6C3C68 + 4 * j) for j in range(3)],
                       [mem.r32(0x0B6C3C94 + 4 * j) for j in range(3)],
                       dsp.bus.read(DSPST, 4), mem.r32(0x0B6C4264),
                       [mem.r32(0x0B6C3C80 + 4 * j) for j in range(5)],
                       (mem.r32(0x09D247A0 + 0x68), mem.r32(0x09D247C4 + 0x68)))
                if cur != last:
                    print(f"     {2 * (i + 1)}M pos {mem.r32(POS) / 150:.2f}", cur, flush=True)
                    last = cur
            if i >= 75:
                continue
            s = dsp.bus.read(DSPST, 4)
            if s in (1, 4):
                loads += 1
            p = mem.r32(POS) / 150.0
            if t_ok is None and want_s + 0.02 < p < want_s + 0.6:
                t_ok = i                        # playing on past the cue
        land = mem.r32(POS) / 150.0
        dev.panel_frame = panl.build_frame(); run(150_000_000)
        for _ in range(60):                     # let a load finish before the next step
            if dsp.bus.read(DSPST, 4) == 2 and 5 not in [mem.r32(PADST + 4 * i) for i in range(3)]:
                break
            run(10_000_000)
        loaded = loads > 0
        good = loaded == want_load and (want_load or t_ok is not None) and want_s - 0.05 < land < want_s + 0.6
        print(f"{label:38s} pad state before {st0}  load {'yes' if loaded else 'no '}"
              f" (want {'yes' if want_load else 'no'})  plays on after "
              f"{'-' if t_ok is None else f'{2 * (t_ok + 1)}M'} steps  "
              f"at {land:6.2f} s (cue {want_s:4.1f})  {'ok' if good else 'WRONG'}",
              flush=True)
        ok &= good

    run(20_000_000)
    tap(709, 37, after=30_000_000)              # PERFORM
    run(250_000_000)
    tap(576, ROW)                                # CALL: pads at 3
    press("page 1 A, first press", 0, 5, True)
    press("page 1 A, second press", 0, 5, False)
    goto(1)
    press("page 2 D, first press", 0, 29, True)
    press("page 2 D, second press", 0, 29, False)
    goto(0); goto(1)
    press("page 1 and back, D (no press between)", 0, 29, False)
    # 2026-11-24: back-to-back loads race in the emulator: with no pause here
    # BOTH builds can lose the track or leave the audio chip in state 4 (old
    # build at PP_W1/PP_W2 = 100M/250M, new build at 0). A short wait between
    # the two load steps avoids that race; both builds were measured with it.
    run(int(os.environ.get("PP_W1", "250000000")))
    goto(0)
    press("page 1 A (pad 1 holds D)", 0, 5, True)
    goto(1)
    run(int(os.environ.get("PP_W2", "0")))
    press("page 2 D (pad 1 holds A)", 0, 29, True)
    press("page 2 E, first press", 1, 37, True)
    goto(0); goto(1)
    press("page 1 and back, E", 1, 37, False)
    print(f"hc_fast (reloads skipped) = {mem.r32(syms['hc_fast']) if 'hc_fast' in syms else 'n/a'}")
    print("RESULT:", "PASS" if ok else "FAIL", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
