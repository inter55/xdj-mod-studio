#!/usr/bin/env python3
"""linked_decks_test.py [MACHINE] -- EMULATOR: UTILITY > LINKED DECKS = SAME
SETTINGS (tools/utility/ut.c ls_tick). The other deck is played by us: its
status record (0x0A8D0150 + player * 0x11C) is written the way the deck's own
receiver stores it. MACHINE = a deck with every mod (mock_install.py)."""
import os, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine           # noqa: E402
from emu import panl                      # noqa: E402
import mysettings as MS, rgb_overview as RO, theme_switch as TS, utility as U      # noqa: E402
REC, OWN = 0x0A8D0150, 0x0A8BE5E8
bad = []


def chk(ok, t):
    print("  ok  " if ok else "FAIL  ", t, flush=True)
    if not ok: bad.append(t)


def check(v): v &= 0x3FFFFFF; return (v ^ v >> 6 ^ v >> 12 ^ v >> 18 ^ v >> 24 ^ 0x2A) & 63
def look_id(n):
    h = 7
    for c in n.encode(): h = (h * 31 + c) & 0xFFFFFFFF
    return h % 254 + 1


def main():
    m = Machine.load(sys.argv[1]); mem = m.mem
    stock = bytes(mem.r8(U.STOCK_TAB + i) for i in range(U.STOCK_N * U.REC))      # today's UTILITY module, freshly started
    base, img, s = U.image(stock)
    for a in range(base, s["end"], 4): mem.w32(a, 0)
    for i, b in enumerate(img): mem.w8(base + i, b)
    for q in U.POOLS: mem.w32(q, s["ut_tab"])
    mem.w32(U.COUNT, U.STOCK_N + U.NOURS); mem.w32(U.TICK, s["ut_tick"])
    run = lambda n: (setattr(mem.dev, "panel_frame", panl.build_frame()), m.cpu.run(limit=int(n) * 4))
    rec = lambda p, o: REC + p * 0x11C + o
    mine = lambda: (mem.r32(rec(2, 0x114)), mem.r32(rec(2, 0x118)) & 0x3FFFFFF)

    def peer(seq, v, name=b"XDJ-700", p=1):
        for i, c in enumerate(name + b"\0"): mem.w8(rec(p, 0x0B) + i, c)
        mem.w32(rec(p, 0x118), v | check(v) << 26); mem.w32(rec(p, 0x114), 0x584D0000 | seq)
    run(600e6); mem.w32(OWN, 2); run(60e6)
    chk(mem.r32(rec(2, 0x114)) == 0, "alone: nothing goes out")
    for i, c in enumerate(b"XDJ-700\0"): mem.w8(rec(1, 0x0B) + i, c)       # a stock 700 (or no mods yet)
    run(60e6); w, v0 = mine(); chk(w == 0x584D0000, f"a second 700: ours goes out, seq 0, settings {v0:#x}")
    # a change here raises the number
    mem.w8(RO.MODE_ADDR, 1); run(60e6); w, v = mine()
    chk(w == 0x584D0001 and v >> 13 & 3 == 1, f"changed here -> seq {w & 0xFFFF}, waveform {v >> 13 & 3}")
    # the other deck changes: waveform 3-band, brake 4X, cue colours, camelot, theme 2
    n = (v & ~(3 << 13 | 7 << 16 | 3 << 20 | 1 << 22 | 31 << 8)) | 2 << 13 | 2 << 16 | 1 << 20 | 1 << 22 | 2 << 8
    peer(7, n); run(900e6); w, v = mine()
    themes = mem.r32(TS.TS_DATA) == 0x57535458
    chk(mem.r8(RO.MODE_ADDR) == 2 and mem.r8(MS.MSBRAKE) == 2 and mem.r32(MS.BRAKE_LIT) == 4 * MS.BRAKE_STOCK
        and mem.r8(MS.MSHCCOL) == 1, "taken over: waveform, brake, cue colours")
    chk(not themes or mem.r8(TS.TS_DATA + 32) == 2, f"taken over: theme {mem.r8(TS.TS_DATA + 32)}")
    chk(w & 0xFFFF == 7 and v == n, f"says the same back: seq {w & 0xFFFF}, {v:#x} == {n:#x}")
    took = mem.r32(s["ut_ls"] + 8); run(200e6); chk(mem.r32(s["ut_ls"] + 8) == took, f"taken once ({took})")
    peer(6, v0); run(100e6); chk(mem.r8(RO.MODE_ADDR) == 2, "an older number is ignored")
    peer(9, n ^ 1 << 13); mem.w32(rec(1, 0x118), mem.r32(rec(1, 0x118)) ^ 1 << 27); run(60e6)
    chk(mem.r8(RO.MODE_ADDR) == 2, "a damaged message is ignored")
    # look: off and on again, then one that is not there
    VE = 0x09A00000
    if mem.r32(VE) == 0x31304556:
        on = mem.r32(VE + 20); nm = mem.r32(VE + 36)
        here = bytes(mem.r8(nm + i) for i in range(16)).split(b"\0")[0].decode()
        peer(10, n & ~255); run(300e6); chk(mem.r32(on) == 0 and mine()[1] & 255 == 0, f"look {here} -> Classic")
        peer(11, n); run(400e6); chk(mem.r32(on) == 1, f"Classic -> {here}")
        peer(12, n & ~255 | look_id("my-own-one")); run(4000e6); w, v = mine()
        chk(mem.r32(on) == 1 and v & 255 == look_id(here), f"a look we have not got: keeps {here} (seq {w & 0xFFFF})")
    # other gear on the network
    peer(0, 0, b"CDJ-3000", 3); run(60e6); chk(mem.r32(rec(2, 0x114)) == 0, "other gear linked: says nothing")
    print("RESULT:", "FAIL " + "; ".join(bad) if bad else "PASS")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
