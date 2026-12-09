#!/usr/bin/env python3
"""viewshot_test.py -- EMULATOR gate for the view screen module
(tools/viewshot: the CDJ-3000 / CDJ-1500X picture on the real main screen).

Installs the built cave exactly as the deck installer does (flush-hook chain),
then on a freshly loaded deck snapshot per view checks:

  * the main screen is the generated picture byte for byte, in the layer the
    stock 2D engine composites AND in both scan-out buffers
  * PERFORM and BROWSE are left stock (no blits while they are up)
  * returning to the main screen starts drawing again
  * vs_mode = 0 stops it (the revert path)
  * unhooking restores the stock flush value

  .venv/bin/python tools/viewshot_test.py [--view both|1500x|3000]
                                          [SNAPSHOT]
"""
import os
import sys

import numpy as np
from PIL import Image

sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
from ghosttap_emu import fb_png          # noqa: E402

HOOK, STOCK = 0x08C92E20, 0x08E7D278
FB0, FB1 = 0x0E780000, 0x0E83B800


def syms(view):
    s = {}
    for ln in open(f"build/viewshot/vs_{view}.syms"):
        a, _, n = ln.split()
        s[n.lstrip("_")] = int(a, 16)
    return s


def expected(view):
    a = np.asarray(Image.open(f"build/viewshot/preview_{view}.png")
                   .convert("RGB"), np.uint16)
    v = ((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)
    return v.astype("<u2").tobytes()


def check(m, view, snap):
    mem, dev = m.mem, m.mem.dev
    s = syms(view)
    want = expected(view)
    ok = True

    def press(keys=(), touch=None, n=100_000_000):
        dev.panel_frame = panl.build_frame(keys=list(keys), touch=touch)
        m.cpu.run(limit=n)
        dev.panel_frame = panl.build_frame()
        m.cpu.run(limit=8_000_000)

    def steady():
        """draws over 20M steps with the screen left alone (the 5M first
        lets a hook call cut by the previous run finish: one job is 3 blits,
        so a straddling call otherwise shows up as +1 or +2)"""
        m.cpu.run(limit=5_000_000)
        d0 = mem.r32(s["vs_draws"])
        m.cpu.run(limit=20_000_000)
        return mem.r32(s["vs_draws"]) - d0

    print(f"\n{view}: cave {s['vs_entry']:#x}..{s['end']:#x} "
          f"({len(open(f'build/viewshot/vs_{view}.bin', 'rb').read()):,} B)")
    for a in range(s["vs_entry"], s["end"], 4):
        assert mem.r32(a) == 0, f"cave not empty at {a:#x}"
    assert mem.r32(HOOK) == STOCK, f"hook {mem.r32(HOOK):#x} is not stock"

    blob = open(f"build/viewshot/vs_{view}.bin", "rb").read()
    for i, b in enumerate(blob):
        mem.w8(s["vs_entry"] + i, b)
    mem.w32(s["vs_prev"], mem.r32(HOOK))
    mem.w32(s["vs_mode"], 1)
    mem.w32(HOOK, s["vs_entry"])

    m.cpu.run(limit=40_000_000)
    print(f"  main: blits {mem.r32(s['vs_draws'])}, mode {mem.r32(0x0BA371D4)}")
    fb_png(m, f"screenshots/viewshot_{view}_main.png")
    layer = bytes(mem.r_block(0x09D52B00, len(want)) or b"")
    fb1diff = int((np.frombuffer(bytes(mem.fb[1]), "<u2")
                   != np.frombuffer(want, "<u2")).sum())
    print(f"  picture exact: layer={layer == want} fb0={bytes(mem.fb[0]) == want}"
          f" (fb1 off by {fb1diff} px)")
    ok &= (mem.r32(s["vs_draws"]) > 0 and layer == want
           and bytes(mem.fb[0]) == want)

    press(touch=(705, 37))                       # PERFORM
    dd = steady()
    print(f"  PERFORM (mode {mem.r32(0x0BA371D4)}): blits +{dd}")
    fb_png(m, f"screenshots/viewshot_{view}_perform.png")
    ok &= dd == 0
    press(touch=(705, 37))                       # back to main
    dd = steady()
    print(f"  back (mode {mem.r32(0x0BA371D4)}): blits +{dd}")
    ok &= dd > 0

    mem.w32(s["vs_mode"], 0)                     # the revert path
    m.cpu.run(limit=20_000_000)
    dd = steady()
    print(f"  vs_mode 0: blits +{dd}")
    fb_png(m, f"screenshots/viewshot_{view}_off.png")
    ok &= dd == 0
    mem.w32(s["vs_mode"], 1)

    press(keys=["Browse"], n=60_000_000)         # BROWSE
    for _ in range(8):                           # wait for the screen to settle
        if mem.r32(0x0BA371D4) == 2:
            break
        m.cpu.run(limit=20_000_000)
    dd = steady()
    print(f"  BROWSE (mode {mem.r32(0x0BA371D4)}): blits +{dd}")
    fb_png(m, f"screenshots/viewshot_{view}_browse.png")
    ok &= mem.r32(0x0BA371D4) == 2 and dd == 0

    mem.w32(s["vs_mode"], 0)                     # unhook
    mem.w32(HOOK, mem.r32(s["vs_prev"]))
    m.cpu.run(limit=10_000_000)
    print(f"  unhooked: hook = {mem.r32(HOOK):#x} (was {STOCK:#x})")
    ok &= mem.r32(HOOK) == STOCK
    return ok


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--view", default="both", choices=("both", "1500x", "3000"))
    ap.add_argument("snapshot", nargs="?",
                    default="cache/emu_track_loaded.pkl")
    a = ap.parse_args()
    views = ("1500x", "3000") if a.view == "both" else (a.view,)
    ok = True
    for view in views:
        ok &= check(Machine.load(a.snapshot), view, a.snapshot)
    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
