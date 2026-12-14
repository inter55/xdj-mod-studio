#!/usr/bin/env python3
"""fps_probe.py [SECONDS] -- READ-ONLY: how many pictures a second does the
deck's screen loop really make? Run it on the main screen with a track
playing, once without and once with the 30 fps mod.

Reads the two instructions of tools/fps30.py (stock or patched), then the
screen loop's own pass counter (0x0E734440, +1 per gui_task pass, 0x08D79088)
and, if the phase meter is installed, its frame counter, against the 1 ms
system clock (0x0B704A80), N seconds apart (default 8). Writes nothing."""
import os
import struct
import sys
import time

sys.path[:0] = [".", "tools"]
PASSES, SYS_MS = 0x0E734440, 0x0B704A80


def main():
    import hid
    from xdj700_usb_shell import PIONEER_VID, open_deck, drain
    from rgb_overview_apply import read_block, send
    import fps30
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 8
    c = [d for d in hid.enumerate() if d["vendor_id"] == PIONEER_VID and d["usage"] == 1]
    if not c:
        sys.exit("no deck on USB")
    draws = None
    if os.path.exists("build/phasemeter/pm.syms"):
        for ln in open("build/phasemeter/pm.syms"):
            a, _, n = ln.split()
            if n == "_pm_draws":
                draws = int(a, 16)
    h = open_deck(PIONEER_VID, c[0]["product_id"], 1)
    try:
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)

        def r32(a):
            return struct.unpack("<I", bytes(read_block(h, a, 4)))[0]
        for a, stock, new, what in fps30.SITES:
            v = struct.unpack("<H", bytes(read_block(h, a, 2)))[0]
            print(f"{what}: {'30 fps' if v == new else 'stock' if v == stock else hex(v)}")

        def snap():
            return r32(SYS_MS), r32(PASSES), r32(draws) if draws else 0
        a = snap()
        time.sleep(secs)
        b = snap()
        s = ((b[0] - a[0]) & 0xFFFFFFFF) / 1000
        print(f"over {s:.1f} s: {(b[1] - a[1]) / s:.1f} screen passes/s"
              + (f", phase meter drawn {(b[2] - a[2]) / s:.1f}/s" if draws else ""))
    finally:
        h.close()


if __name__ == "__main__":
    main()
