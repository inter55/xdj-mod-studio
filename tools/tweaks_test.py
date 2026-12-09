#!/usr/bin/env python3
"""tweaks_test.py -- EMULATOR: tools/tweaks (tw.c) unit checks on the real
SH-4 code inside a running deck image.

    .venv/bin/python tools/tweaks_test.py [SNAP]

QUANTIZE BEAT VALUE: tw_qbeat() with a fake caller frame for every covered
site, every beat value, positions across the beat, QUANTIZE on and off,
compared with a Python model of the XDJ-1000MK2's sub-beat rule.
"""
import os
import random
import sys
sys.path[:0] = [".", "tools"]
from emu.machine import Machine          # noqa: E402
from link_emu import call                # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAME = 0x0F400000
QFLAG = 0x0C0E6B5C                  # deck QUANTIZE state (0 = off)
SITES = [(0x08C0B022, 0x18, 0x2C, 0x7C, 0xB8, 1), (0x08C0B05A, 0x18, 0x2C, 0x7C, 0xB8, 0),
         (0x08C0E4A0, 0x30, 0x44, 0xC0, 0, 1), (0x08C09FBC, 0x18, 0x2C, 0x60, 0, 1)]


def syms():
    s = {}
    for ln in open(os.path.join(ROOT, "build/tweaks/tw.syms")):
        a, _, n = ln.split()
        s[n.lstrip("_")] = int(a, 16)
    return s


def model(q, prev, nxt, pos, d, ms):
    if q == 0 or nxt <= prev or nxt - prev > 10000:
        return ms
    L, sub = nxt - prev, 1 << q
    if d:
        if pos > nxt:
            return ms
        p = max(pos, prev)
        k = ((p - prev) << q) // L + 1
        return prev + ((k * L) >> q) if k < sub else nxt
    if pos < prev:
        return ms
    p = min(pos, nxt)
    j = ((p - prev) << q) // L
    return prev + ((j * L) >> q) if j else prev


def main():
    snap = sys.argv[1] if len(sys.argv) > 1 else "cache/emu_mainscreen.pkl"
    m = Machine.load(snap)
    mem, c = m.mem, m.cpu
    s = syms()
    blob = open(os.path.join(ROOT, "build/tweaks/tw.bin"), "rb").read()
    for i, b in enumerate(blob):
        mem.w8(s["tw_head"] + i, b)
    for a in range(s["tw_head"] + len(blob), s["end"], 4):
        mem.w32(a, 0)
    old_q = mem.r32(QFLAG)
    rng = random.Random(7)
    bad = n = 0
    for ret, po, no, so, mo, d in SITES:
        for q in range(4):
            for flag in (1, 0):
                for _ in range(40):
                    prev = rng.randrange(1000, 500000)
                    nxt = prev + rng.choice((468, 500, 517, 600, 1000))
                    pos = rng.randrange(prev - 50, nxt + 50)
                    ms = nxt if d else prev
                    mem.w32(FRAME + po, prev); mem.w32(FRAME + no, nxt)
                    mem.w32(FRAME + so, pos)
                    if mo:
                        mem.w32(FRAME + mo, 2)
                    mem.w32(s["tw_qv"], q); mem.w32(s["tw_csp"], FRAME)
                    mem.w32(s["tw_cret"], ret); mem.w32(QFLAG, flag)
                    got = call(m, c, s["tw_qbeat"], ms)
                    want = model(q, prev, nxt, pos, d, ms) if flag else ms
                    n += 1
                    if got != want:
                        bad += 1
                        if bad <= 5:
                            print(f"MISMATCH site {ret:#x} q {q} flag {flag} prev {prev} "
                                  f"next {nxt} pos {pos}: got {got} want {want}")
    # mode 1 (jump at once) and an unknown caller stay stock
    mem.w32(FRAME + 0xB8, 1); mem.w32(s["tw_cret"], 0x08C0B022); mem.w32(s["tw_qv"], 2)
    mem.w32(QFLAG, 1)
    stock1 = call(m, c, s["tw_qbeat"], 12345) == 12345
    mem.w32(s["tw_cret"], 0x08C00000)
    stock2 = call(m, c, s["tw_qbeat"], 12345) == 12345
    mem.w32(QFLAG, old_q)
    print(f"{n} cases, {bad} mismatches; mode 1 stock: {stock1}; unknown caller stock: {stock2}")
    ok = bad == 0 and stock1 and stock2
    print("RESULT:", "PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
