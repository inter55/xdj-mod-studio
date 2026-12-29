#!/usr/bin/env python3
"""frametime.py [SECONDS] | emu SNAP -- how many ms does one screen draw take on the
real deck, and how many pictures a second come out?

Puts a 72-byte timer around the stock draw call (pool 0x08D79160 -> FUN_08DB5E6A,
its only user), reads the totals after N seconds (default 10), removes the timer
again. RAM only. Run it on the main screen with a track playing; a draw longer
than 32 ms is why the 30 fps mod would show no difference.
"""
import os
import struct
import sys
import time
sys.path[:0] = [".", "tools"]

POOL, DRAW = 0x08D79160, 0x08DB5E6A
CAVE, DATA = 0x099F7F00, 0x099F7F60        # between FLAC+Opus (ends 0x099F7DD0) and the looks' second code piece; was behind the title key, which grew over it (2026-12-28)
SYS_MS = 0x0B704A80
CODE = bytes.fromhex("224f862f962f0bd80bd082690b4009008261983109d222630173322221531c33311222533631008b1212f669f668264f0b000900804a700b6a5edb08" + DATA.to_bytes(4, "little").hex())
CODE += bytes(-len(CODE) % 4)


def report(ms, n, total, worst):
    s = ms / 1000
    print(f"{n / s:.1f} pictures/s over {s:.1f} s; one draw: average "
          f"{total / max(n, 1):.1f} ms, worst {worst} ms")


def emu(snap):
    from emu.machine import Machine
    m = Machine.load(snap)
    mem = m.mem
    for i, v in enumerate(CODE):
        mem.w8(CAVE + i, v)
    assert mem.r32(POOL) == DRAW
    mem.w32(POOL, CAVE)
    t = mem.r32(SYS_MS)
    m.cpu.run(limit=200_000_000)
    n, tot, worst = (mem.r32(DATA + 4 * i) for i in range(3))
    report(mem.r32(SYS_MS) - t, n, tot, worst)
    print("RESULT:", "PASS" if n > 10 and tot else "FAIL", "(emulator times mean nothing)")


def deck(secs):
    import hid
    import fps30
    from xdj700_usb_shell import PIONEER_VID, open_deck, drain
    from rgb_overview_apply import read_block, send
    c = [d for d in hid.enumerate() if d["vendor_id"] == PIONEER_VID and d["usage"] == 1]
    if not c:
        sys.exit("no deck on USB")
    h = open_deck(PIONEER_VID, c[0]["product_id"], 1)

    def rd(a, n):
        return bytes(read_block(h, a, n))

    def lw(a, v):
        send(h, f"{a:x},{v:x}LW", 0.2)
    try:
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)
        if struct.unpack("<I", rd(POOL, 4))[0] != DRAW:
            sys.exit("FAIL: draw call word is not stock - nothing written")
        if any(rd(CAVE, 0x100)):
            sys.exit("FAIL: timer memory is not empty - nothing written")
        v = struct.unpack("<H", rd(fps30.SITES[0][0], 2))[0]
        print("30 fps mod:", "on" if v == fps30.SITES[0][2] else "off")
        for i in range(0, len(CODE), 4):
            lw(CAVE + i, struct.unpack_from("<I", CODE, i)[0])
        if rd(CAVE, len(CODE)) != CODE:
            sys.exit("FAIL: timer code read-back - not armed")
        try:
            lw(POOL, CAVE)
            time.sleep(0.3)
            a = struct.unpack("<3I", rd(DATA, 12)), struct.unpack("<I", rd(SYS_MS, 4))[0]
            time.sleep(secs)
            b = struct.unpack("<3I", rd(DATA, 12)), struct.unpack("<I", rd(SYS_MS, 4))[0]
        finally:
            lw(POOL, DRAW)
        back = struct.unpack("<I", rd(POOL, 4))[0] == DRAW
        report(b[1] - a[1], b[0][0] - a[0][0], b[0][1] - a[0][1], b[0][2])
        time.sleep(0.3)                           # let a running draw leave the timer
        for x in list(range(CAVE, CAVE + len(CODE), 4)) + [DATA, DATA + 4, DATA + 8]:
            lw(x, 0)
        print("RESULT:", "PASS - timer removed" if back else "FAIL - switch the deck off and on")
    finally:
        h.close()


if __name__ == "__main__":
    if sys.argv[1:2] == ["emu"]:
        emu(sys.argv[2])
    else:
        deck(float(sys.argv[1]) if len(sys.argv) > 1 else 10)
