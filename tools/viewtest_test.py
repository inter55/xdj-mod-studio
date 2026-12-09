#!/usr/bin/env python3
"""viewtest_test.py -- EMULATOR: VIEW TEST 1 (3000-style REMAIN time).
Installs build/viewtest/vt.bin on the flush pool (chained), plays, checks the
new digits are drawn every frame, follow the real remaining time, that
vt_mode 0 / MODS OFF stop it and BROWSE is never painted.
Screens: screenshots/viewtest_{stock,main,browse}.png

    .venv/bin/python tools/viewtest_test.py [SNAPSHOT]
"""
import os, sys
sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
from ghosttap_emu import fb_png          # noqa: E402

SNAP = sys.argv[1] if len(sys.argv) > 1 else "cache/user_icbto_playing.pkl"
POOL = 0x08C92E20
MSOFF = 0x081DBDF1


def syms():
    s = {}
    for ln in open("build/viewtest/vt.syms"):
        a, _, n = ln.split()
        s[n.lstrip("_")] = int(a, 16)
    return s


def main():
    m = Machine.load(SNAP)
    mem, dev = m.mem, m.mem.dev
    run = lambda n: m.cpu.run(limit=n)                  # noqa: E731
    s = syms()
    run(30_000_000)
    fb_png(m, "screenshots/viewtest_stock.png")
    b = open("build/viewtest/vt.bin", "rb").read()
    for a in range(s["vt_entry"], s["end"], 4):
        assert mem.r32(a) == 0, f"cave not empty at {a:#x}"
    for i, x in enumerate(b):
        mem.w8(s["vt_entry"] + i, x)
    prev = mem.r32(POOL)
    mem.w32(s["vt_prev"], prev)
    mem.w32(POOL, s["vt_entry"])
    print(f"pool was {prev:#x}")
    ok = True
    run(40_000_000)
    d1, r1 = mem.r32(s["vt_draws"]), mem.r32(s["vt_last"])
    run(40_000_000)
    d2, r2 = mem.r32(s["vt_draws"]), mem.r32(s["vt_last"])
    fb_png(m, "screenshots/viewtest_main.png")
    lms = mem.r32(0x0BA3C050) * 20 // 3
    want = lms - mem.r32(0x0C0E6D20)
    print(f"draws {d1} -> {d2}, remain {r1} -> {r2} ms (deck now {want})")
    ok &= d1 > 0 and d2 > d1 and r2 < r1 and abs(r2 - want) < 400
    d0 = mem.r32(s["vt_draws"]); mem.w32(s["vt_mode"], 0); run(20_000_000)
    print(f"vt_mode 0: +{mem.r32(s['vt_draws']) - d0}")
    ok &= mem.r32(s["vt_draws"]) == d0
    mem.w32(s["vt_mode"], 1)
    d0 = mem.r32(s["vt_draws"]); mem.w8(MSOFF, 1); run(20_000_000)
    print(f"MODS OFF: +{mem.r32(s['vt_draws']) - d0}")
    ok &= mem.r32(s["vt_draws"]) == d0
    mem.w8(MSOFF, 0)
    dev.panel_frame = panl.build_frame(touch=(165, 37)); run(30_000_000)
    dev.panel_frame = panl.build_frame(); run(80_000_000)
    d0 = mem.r32(s["vt_draws"]); run(40_000_000)
    fb_png(m, "screenshots/viewtest_browse.png")
    print(f"browse (mode {mem.r32(0x0BA371D4)}): +{mem.r32(s['vt_draws']) - d0}")
    ok &= mem.r32(s["vt_draws"]) == d0
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
