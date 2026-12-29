#!/usr/bin/env python3
"""listinfo.py -- BPM + key in the track list (tools/listinfo/li.c): addresses
and the emulator install. Test: tools/listinfo_test.py; deck: listinfo_apply.py"""
import os
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FLUSH, COL, COL0 = 0x08C92E20, 0x08CE0E24, 0x08C248FA     # hooks: display flush, "column of a list row" (one user)
BASE, LIMIT = 0x09960000, 0x09966000


def syms(d=None):
    return {x.split()[2].lstrip("_"): int(x.split()[0], 16) for x in open(os.path.join(d or R + "/build/listinfo", "li.syms"))}


def code(d=None):
    return open(os.path.join(d or R + "/build/listinfo", "li.bin"), "rb").read()


def install(mem):
    s, b = syms(), code()
    assert s["li_entry"] == BASE and s["end"] <= LIMIT and mem.r32(COL) in (COL0, s["li_col"])
    for i in range(s["end"] - BASE):
        mem.w8(BASE + i, b[i] if i < len(b) else 0)
    mem.w32(s["li_prev"], mem.r32(FLUSH))
    mem.w32(COL, s["li_col"])
    mem.w32(FLUSH, s["li_entry"])
    return s
