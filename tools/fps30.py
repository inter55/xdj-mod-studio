#!/usr/bin/env python3
"""fps30.py -- 30 fps screen (stock 20), as a RAM mod.

Stock screen loop (gui_task FUN_08d78f0e, priority 7, lowest but DB/artwork):
render (FUN_08db5e6a), then sleep until 50 ms have passed since the render
started (the 50 is a stack local read back at 0x08d790ac each pass), then wait
for its flip (the LCD frame interrupt swaps buffers on the 60 Hz refresh).
The GUI timers are credited a constant 50 per pass (`mov #50,r4` at
0x08db697e) -- they keep real time only because every pass lasts >= 50 ms.
(Map credit: the 700 EVO project's fps notes; re-read here from our image.)

This mod changes two instructions, each one 16-bit write:
  0x08d790ac  mov.l @(12,r15),r1 (51f3)  ->  mov #32,r1 (e120)   wait 32 ms
  0x08db697e  mov #50,r4         (e432)  ->  mov #33,r4 (e421)   timer credit
A render starts just after a flip (on a refresh), sleeps to +32 ms, and the
flip then lands on the second refresh after it: 33.3 ms = 30 fps. A frame that
takes longer than 32 ms to draw shows at the next refresh, as in stock.

    fps30.py emu            emulator: screen passes per 60 refreshes, stock vs 30
    fps30.py [--revert]     deck (one shell session, fail-stop, read back)
"""
import os
import sys
sys.path[:0] = [".", "tools"]

SITES = [  # (address, stock halfword, new halfword, what)
    (0x08D790AC, 0x51F3, 0xE120, "GUI wait 50 -> 32 ms"),
    (0x08DB697E, 0xE432, 0xE421, "GUI timer credit 50 -> 33"),
]
PASSES = 0x0E734440        # loop counter: +1 per gui_task pass (0x08d79088)


def plan(revert=False):
    """[(addr, expected_now, write)]"""
    return [(a, n if revert else o, o if revert else n) for a, o, n, _ in SITES]


def install(mem, revert=False):
    for a, old, new in plan(revert):
        assert mem.r16(a) in (old, new), f"{a:#x} = {mem.r16(a):#06x}: not stock/ours"
        mem.w16(a, new)


def emu():
    """The emulator's 60 Hz refresh runs ~18x faster than the CPU relative to
    the deck (455k steps per refresh vs ~8.3M cycles), so it cannot show a
    frame rate. Gate: the patched loop runs, the screen still responds
    (BROWSE opens), revert gives the stock bytes back, no CPU exception."""
    import numpy as np
    from emu.machine import Machine
    from emu import panl
    snap = os.environ.get("SNAP", "cache/emu_mainscreen.pkl")
    m = Machine.load(snap)
    mem, c, dev = m.mem, m.cpu, m.mem.dev
    install(mem)
    ok = all(mem.r16(a) == n for a, o, n, _ in SITES)
    print("patched:", ok)
    c.run(limit=100_000_000)
    fb0 = np.frombuffer(bytes(mem.fb[0]) + bytes(mem.fb[1]), np.uint8)
    dev.panel_frame = panl.build_frame(keys=["Browse"])
    c.run(limit=20_000_000)
    dev.panel_frame = panl.build_frame()
    c.run(limit=200_000_000)
    fb1 = np.frombuffer(bytes(mem.fb[0]) + bytes(mem.fb[1]), np.uint8)
    diff = int((fb0 != fb1).sum())
    print(f"BROWSE press changed {diff} screen bytes")
    ok &= diff > 10000
    install(mem, revert=True)
    ok &= all(mem.r16(a) == o for a, o, n, _ in SITES)
    print("RESULT:", "PASS" if ok else "FAIL")
    return ok


def deck(revert=False):
    import hid
    from xdj700_usb_shell import PIONEER_VID, open_deck, drain
    from rgb_overview_apply import send, read_block
    c = [d for d in hid.enumerate() if d["vendor_id"] == PIONEER_VID and d["usage"] == 1]
    if not c:
        sys.exit("no deck on USB")
    h = open_deck(PIONEER_VID, c[0]["product_id"], 1)
    try:
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)

        def r16(a):
            b = read_block(h, a, 2)
            return b[0] | b[1] << 8
        p = plan(revert)
        for a, want, _ in p:
            v = r16(a)
            if v not in (want, _):
                sys.exit(f"FAIL: {a:#x} = {v:#06x}, expected {want:#06x} (other firmware?)")
        for a, want, new in p:
            if r16(a) == new:
                print(f"{a:#x} already {new:#06x}")
                continue
            send(h, f"{a:X},{new:X}WW", 0.5)
            v = r16(a)
            print(f"{a:#x} -> {v:#06x}", "ok" if v == new else "FAIL")
            if v != new:
                sys.exit("FAIL: read-back")
        print("RESULT: PASS", "(stock 20 fps)" if revert else "(30 fps)")
    finally:
        h.close()


if __name__ == "__main__":
    if sys.argv[1:2] == ["emu"]:
        sys.exit(0 if emu() else 1)
    deck("--revert" in sys.argv)
