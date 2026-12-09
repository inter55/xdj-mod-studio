#!/usr/bin/env python3
"""flac_seek_emu.py -- needle search and SEARCH-button speed, FLAC vs WAV,
emulator with the real audio chip (GitHub report 2026-12-07: with the FLAC
mod, needle search freezes for seconds; the search buttons barely move).

    FIX=<snapshot from vfile_emu_test SAVE=..., cursor on row 1> \
      .venv/bin/python tools/flac_seek_emu.py flac|wav

Same audio as FLAC (row 0) and WAV (row 1). Loads the row, waits for play,
then (1) touches the overview at 70 %: deck seconds (SH steps / 500 M) until
the playhead sits there AND the audio chip plays again; (2) holds the
SEARCH button (TrackFwd) for 3 deck seconds: how far the playhead moved.
Prints the FLAC layer's counters (stick reads/seeks) for both.
"""
import os
import sys
sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
import vfile_emu_test as V               # noqa: E402

POS, LEN, DSPST = 0x0C0E6D18, 0x0BA3C050, 0x11837BF8
HZ = 500_000_000
SL = 5_000_000


def main():
    kind = sys.argv[1] if len(sys.argv) > 1 else "flac"
    m = Machine.load(os.environ["FIX"])
    mem, dev = m.mem, m.mem.dev
    d = mem.dev.dspemu
    s = V.syms()
    st = lambda: [mem.r32(s["vf_stats"] + 4 * i) for i in range(7)]   # noqa: E731
    dst = lambda: d.bus.read(DSPST, 4)                                 # noqa: E731
    run = lambda n: m.cpu.run(limit=n)                                 # noqa: E731
    if kind == "flac":
        mem.w16(V.ROT, (mem.r16(V.ROT) - 1) & 0xFFFF); run(20_000_000)
    V.key(m, "RotaryPush", 120_000_000)
    t = 0
    while dst() != 2 and t < int(os.environ.get("LOADS", "40")) * HZ:
        run(SL); t += SL
    length = mem.r32(LEN)
    print(f"{kind}: loaded, audio chip state {dst()} after {t / HZ:.2f} s, "
          f"length {length / 150:.1f} s, layer {st()}", flush=True)
    run(400_000_000)
    p0, s0 = mem.r32(POS), st()
    want = int(length * 0.7)
    x = 116 + int(500 * 0.7)
    dev.panel_frame = panl.build_frame(touch=(x, 415))
    t, landed, back = 0, None, None
    while t < 30 * HZ // 4:
        run(SL); t += SL
        if t == 6 * SL:
            dev.panel_frame = panl.build_frame()
        p = mem.r32(POS)
        if landed is None and abs(p - want) < 150 * 3:
            landed = t
        if landed is not None and dst() == 2 and p > want - 150 * 3 + 30:
            back = t
            break
    s1 = st()
    print(f"needle {p0 / 150:.1f} -> want {want / 150:.1f} s: playhead there after "
          f"{(landed or 0) / HZ:.2f} s, playing again after {(back or 0) / HZ:.2f} s "
          f"(None = never: {landed is None}/{back is None}); layer delta "
          f"{[b - a for a, b in zip(s0, s1)]}", flush=True)
    run(300_000_000)
    p0, s0 = mem.r32(POS), st()
    dev.panel_frame = panl.build_frame(keys=["TrackFwd"])
    run(3 * HZ)
    dev.panel_frame = panl.build_frame(); run(50_000_000)
    p1, s1 = mem.r32(POS), st()
    print(f"search 3 s held: playhead {p0 / 150:.1f} -> {p1 / 150:.1f} s "
          f"(+{(p1 - p0) / 150:.1f} s); layer delta {[b - a for a, b in zip(s0, s1)]}")
    print(f"vf_stats = [probes, flac opens, vreads, decodes, ...]")


if __name__ == "__main__":
    main()
