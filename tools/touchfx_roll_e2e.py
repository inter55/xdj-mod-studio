#!/usr/bin/env python3
"""touchfx_roll_e2e.py -- EMULATOR ONLY: TOUCH FX ROLL drives the deck's own
beat loop, end to end, through the native touch path.

    .venv/bin/python tools/touchfx_roll_e2e.py [SNAP]

SNAP (default cache/emu_fx_playing.pkl) = the real audio chip playing a
track. PERFORM, TOUCH FX tab, ROLL, then per beat column (env COLS=0,1,..,
0 = 1/16 beat .. 6 = 4 beats) hold a finger there and lift. The play
position word (0x0C0E6D18, 1/150 s) is sampled.

PASS = while held the position keeps jumping back inside a window as long as
the column says; after the lift it only moves forward and the loop pads have
their own sizes again; no effect word (argument "low": finger low on the pad
= the filter runs with the roll); no DSP error.
"""
import os
import sys
sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
import perform_pads as PP                # noqa: E402
import touchfx as TF                     # noqa: E402

POS = 0x0C0E6D18
KEYB = 0x0B6C7A28
SAMPLE = 20_000_000                      # SH steps per sample (~40 ms)


def main():
    global SAMPLE
    snap = sys.argv[1] if len(sys.argv) > 1 else "cache/emu_fx_playing.pkl"
    m = Machine.load(snap)
    mem, c, d = m.mem, m.cpu, m.mem.dev.dspemu
    assert d is not None, "snapshot has no real audio chip"
    ok = True

    def chk(label, good):
        nonlocal ok
        print(("  ok   " if good else "CHECK FAIL: ") + label, flush=True)
        ok &= bool(good)

    def run(n, xy=None):
        mem.dev.panel_frame = panl.build_frame(touch=xy) if xy else panl.build_frame()
        c.run(limit=n)

    PP.install(mem)
    s = TF.install(mem)
    mem.w32(s["tfx_engine"], 1)             # flashed updates: the small engine, ROLL = the deck's loop
    v = lambda n: mem.r32(s[n])             # noqa: E731

    def tap(xy, hold=8_000_000, after=12_000_000):
        run(hold, xy)
        run(after)

    for _ in range(3):
        if mem.r32(PP.MODEW) == 7:
            break
        tap((705, 37), 3_000_000, 8_000_000)
    chk("PERFORM screen", mem.r32(PP.MODEW) == 7)
    tap(TF.TAB)
    chk("panel open", v("tfx_mode") == 1)
    roll = (TF.RX + TF.GB_W // 2, TF.GB_Y0 + 3 * TF.GB_DY + TF.GB_H // 2)   # grid 6 (row 4, left)
    tap(roll)
    chk("ROLL selected", v("tfx_eff") == 6)

    def trace(n, xy=None):
        out = []
        for _ in range(n):
            run(SAMPLE, xy)
            out.append(mem.r32(POS) / 150.0)
        print("   ", " ".join(f"{p:.2f}" for p in out), flush=True)
        return out

    def loops(tr):
        back = sum(1 for a, b in zip(tr, tr[1:]) if b < a - 0.01)
        return back, max(tr) - min(tr)

    word0 = mem.r32(TF.KEYWORD)
    tabs = [mem.r32(0xA80D6220 + 4 * i) for i in range(12)]
    beat = 6000.0 / mem.r16(0x09D24692)
    y = TF.PAD[1] + 20                              # top of the pad: no filter
    print(f"before (a beat = {beat:.3f} s):")
    trace(4)
    cols = [int(x) for x in os.environ.get("COLS", "0,1,2,3,4,5").split(",")]
    for n in cols:
        want = beat / 16 * 2 ** n
        xy = (TF.PAD[0] + int((TF.PAD[2] - TF.PAD[0]) * (n + .5) / 7), y)
        SAMPLE = 7_300_000 if n < 3 else 20_000_000
        print(f"held, {('1/16', '1/8', '1/4', '1/2', '1', '2', '4')[n]} beat ({want:.3f} s):")
        lead = trace(int((8 if n > 2 else 24) + want / .03 * 20_000_000 / SAMPLE / 1.5), xy)
        h = trace(max(24, int(2.6 * want / .04 * 20_000_000 / SAMPLE)), xy)
        b, w = loops(h)
        chk(f"  loops (back jumps {b}), window {w:.3f} s", b >= 2 and want * .55 < w < want * 1.12 + .012)
        SAMPLE = 20_000_000
        chk("  one roll per hold", v("tfx_rolls") == cols.index(n) + 1)
        post = trace(14)
        b3, _ = loops(post[4:])
        chk(f"  plays on after the lift ({post[4]:.2f} -> {post[-1]:.2f})", b3 == 0 and post[-1] - post[4] > 0.25)
        chk("  the pads' own sizes are back", tabs == [mem.r32(0xA80D6220 + 4 * i) for i in range(12)])
    if "low" in sys.argv:                           # finger low: loop + filter together
        mem.w16(0x08D36B3A, 0x0009)                 # what the engine installer does (this snapshot is from before it)
        run(30_000_000, (TF.PAD[0] + 200, TF.PAD[3] - 40))
        w = mem.r32(TF.KEYWORD)
        print("   ", {k: v(k) for k in ("tfx_mode", "tfx_eff", "tfx_y", "tfx_touching", "tfx_roll", "tfx_on", "tfx_engine")},
              "MT", mem.r8(0x0B6C4308), "site", hex(mem.r16(0x08D36B3A)))
        chk(f"low on the pad: filter word {w:#x} while rolling", w >> 29 == 5 and w >> 26 & 7 == 0 and v("tfx_roll") == 1)
        run(20_000_000)
        chk("off again after the lift", mem.r32(TF.KEYWORD) in (word0, TF.WORD_OFF, TF.IDLE))
    chk("RELOOP/EXIT released", v("tfx_rexit") == 0 and not mem.r8(KEYB + 86) & 0x10)
    chk(f"no FX word to the audio chip ({mem.r32(TF.KEYWORD):#x})",
        mem.r32(TF.KEYWORD) in (word0, TF.WORD_OFF, TF.IDLE) and v("tfx_active") == 0)
    chk("audio chip no error", d.error is None)
    print("RESULT:", "PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
