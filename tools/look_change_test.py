#!/usr/bin/env python3
"""look_change_test.py -- one look straight to another (UTILITY > SCREEN LOOK).

Runs the REAL compiled view engine (ve.elf) on a bare SH-4 with two small
made-up designs -- no firmware, no deck. 2026-12-23, real decks: every change
between two looks froze the deck. The engine dropped the old design first and
then read its button list at address 0. The emulator has zeros there and went
on; with anything else there it freezes too. So here: any access below 0x08000000 fails, and the old look's
touch spots must be back at the deck's own places.
Run: .venv/bin/python tools/look_change_test.py [ve.elf]
"""
import struct
import sys

import hide_beats_test as H                        # also the paths
import lz
from viewengine_wavematch_test import Mem

ELF = sys.argv[1] if sys.argv[1:] else "build/viewengine/ve.elf"
OLD, NEW, PACK, MODEW = 0x09A0D000, 0x09AE0000, 0x09A40000, 0x0BA371D4
STOCK = {11: (700, 60, 90, 40), 12: (700, 110, 90, 40), 20: (10, 400, 80, 30)}


class Strict(Mem):
    def __init__(self):
        super().__init__()
        self.low = []

    def _p(self, a):
        if (a & 0x1FFFFFFF) < 0x08000000:
            self.low.append(a)
        return super()._p(a)


def design(dx):
    """header (list of controls at 0x100) and three buttons moved by dx"""
    h = [0] * 64
    h[0], h[11] = 0x31304556, 0x100
    b = struct.pack("<64I", *h) + struct.pack("<I", len(STOCK))
    for z, r in STOCK.items():
        b += struct.pack("<BB8hHI", z, 0, *r, r[0] - dx, r[1] + 5, r[2], r[3], 0, 0)
    return b.ljust(0x400, b"\0")


def change(good):
    H.Mem = Strict
    b = H.Box(ELF, 0x09A00000)
    m = b.m
    spot = lambda z: tuple(m.r32(H.ZONES + 0x14 * z + 4 * i) for i in range(4))    # noqa: E731
    for z, r in STOCK.items():
        for i, v in enumerate(r):
            m.w32(H.ZONES + 0x14 * z + 4 * i, v)
    m.put(OLD, design(30))
    b.set("cb", OLD); b.set("ve_blob", OLD); b.set("ve_on", 1)
    b.call("zones", 1)
    H.chk("the old look moved its buttons", spot(11) == (670, 65, 90, 40) and m.r32(b.sy["ve_zones_on"]) == 1)
    new = design(50)
    p = lz.pack(new)
    s = 5381
    for c in new:
        s = (s * 33 + c) & 0xFFFFFFFF
    m.put(PACK, p)
    for i, v in enumerate((PACK, len(p), NEW, 0x1000, len(new), s if good else s ^ 1)):
        m.w32(b.sy["ve_lz"] + 4 * i, v)
    b.set("ve_on", 2)                              # as ut.c lk_commit() leaves it
    m.w32(MODEW, 9)                                # a screen without a design: only the change itself runs
    m.low.clear()
    b.call("ve_flush", 0, 0)
    what = "a good look" if good else "a damaged one"
    H.chk(f"{what}: nothing read or written at address 0 {[hex(a) for a in m.low[:3]]}", not m.low)
    H.chk(f"{what}: the buttons are back at the deck's own places", all(spot(z) == r for z, r in STOCK.items()))
    H.chk(f"{what}: engine {'on' if good else 'off'}", m.r32(b.sy["ve_on"]) == int(good) and m.r32(b.sy["ve_zones_on"]) == 0)
    H.chk(f"{what}: {'the new design is in' if good else 'counted'}",
          m.r32(b.sy["ve_blob"]) == NEW and m.get(NEW, len(new)) == new if good else m.r32(b.sy["ve_lz_bad"]) == 1)


if __name__ == "__main__":
    change(True); change(False)
    print("RESULT:", "PASS" if not H.bad else f"{H.bad} FAILED")
    sys.exit(H.bad != 0)
