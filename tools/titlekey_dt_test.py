#!/usr/bin/env python3
"""titlekey_dt_test.py -- EMULATOR: double-tap MASTER TEMPO opens PERFORM on
the KEY SHIFT tab, and MASTER TEMPO ends where it was. A single tap does
nothing extra. Needs the PERFORM pads (installed here).

    .venv/bin/python tools/titlekey_dt_test.py [SNAPSHOT]
"""
import os, sys
sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
from ghosttap_emu import fb_png          # noqa: E402
import perform_pads as PP                # noqa: E402

SNAP = sys.argv[1] if len(sys.argv) > 1 else "cache/emu_dsp_playing7.pkl"
FLUSH, TOUCH = 0x08C92E20, 0x08D5278C
MODEW, MTW = 0x0BA371D4, 0x0B6C4308


def syms():
    s = {}
    for ln in open("build/titlekey/tk.syms"):
        a, _, n = ln.split()
        s[n.lstrip("_")] = int(a, 16)
    return s


def main():
    m = Machine.load(SNAP)
    mem, dev = m.mem, m.mem.dev
    run = lambda n: m.cpu.run(limit=n)               # noqa: E731
    PP.install(mem)
    s = syms(); b = open("build/titlekey/tk.bin", "rb").read()
    for i, x in enumerate(b):
        mem.w8(s["tk_entry"] + i, x)
    for a in range((s["tk_entry"] + len(b) + 3) & ~3, s["end"], 4):
        mem.w32(a, 0)
    mem.w32(s["tk_mode"], 1)
    mem.w32(s["tk_prev"], mem.r32(FLUSH)); mem.w32(FLUSH, s["tk_entry"])
    mem.w32(s["tk_prev_touch"], mem.r32(TOUCH)); mem.w32(TOUCH, s["tk_touch_entry"])
    run(40_000_000)

    def tap_mt(hold=12_000_000, gap=12_000_000):
        dev.panel_frame = panl.build_frame(keys=["MasterTempo"]); run(hold)
        dev.panel_frame = panl.build_frame(); run(gap)

    ok = True
    mw0, mt0 = mem.r32(MODEW), mem.r8(MTW)
    print(f"start: screen {mw0}, MT {mt0}")
    # single tap: MT flips, nothing else
    tap_mt(); run(200_000_000)
    mt1 = mem.r8(MTW)
    print(f"single tap: MT {mt0}->{mt1}, screen {mem.r32(MODEW)}, double taps {mem.r32(s['tk_dt'])}")
    ok &= mt1 != mt0 and mem.r32(MODEW) == mw0 and mem.r32(s["tk_dt"]) == 0
    tap_mt(); run(200_000_000)                        # back, slowly: no double
    print(f"slow second tap: MT {mem.r8(MTW)}, double taps {mem.r32(s['tk_dt'])}")
    ok &= mem.r8(MTW) == mt0 and mem.r32(s["tk_dt"]) == 0
    # double tap
    tap_mt(gap=4_000_000); tap_mt(gap=4_000_000)
    for _ in range(30):
        run(40_000_000)
        if mem.r32(MODEW) == 7 and mem.r8(PP.PST + 2) == 2:
            break
    run(120_000_000)
    fb_png(m, "screenshots/titlekey_dt_keyshift.png")
    print(f"double tap: double taps {mem.r32(s['tk_dt'])}, screen {mem.r32(MODEW)}, "
          f"pads mode {mem.r8(PP.PST + 2)} (2 = KEY SHIFT), MT {mem.r8(MTW)} (was {mt0})")
    print("tk_fwd", [mem.r32(s["tk_fwd"] + 4 * i) for i in range(3)], "touch pool", hex(mem.r32(TOUCH)))
    ok &= mem.r32(s["tk_dt"]) == 1 and mem.r32(MODEW) == 7 and mem.r8(PP.PST + 2) == 2 \
        and mem.r8(MTW) == mt0
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
