#!/usr/bin/env python3
"""bjqueue.py [emu [FIXTURE]] -- beat-jump retry module (tools/bjqueue/).

install(mem): write the module into an emulated deck (after the PERFORM pads)
and point the flush hook + the two range-check pools at it.

emu: quick repeated taps on BEAT JUMP 8/16/32/64 (fwd + rev) with the real
audio chip; every tap must end up as one jump of the right size (some land a
little later). Without the module the same run drops about 2 in 3."""
import os
import struct
import subprocess
import sys

sys.path[:0] = [".", "tools"]
OUT = "build/bjqueue"
HOOK_TOUCH = 0x08D5278C
POOL0, POOL1 = 0x08D43440, 0x08D43444          # handler's range-check calls
STOCK0, STOCK1 = 0x08D2E876, 0x08D2E856


def syms(path=f"{OUT}/bj.syms"):
    out = {}
    for line in open(path):
        p = line.split()
        if len(p) == 3:
            out[p[2].lstrip("_")] = int(p[0], 16)
    return out


def build(emu=False):
    env = dict(os.environ)
    if emu:     # the emulator's 1 ms clock runs ~6-8x fast: stretch the timings
        env["BJ_CFLAGS"] = "-DRETRY_MS=800u -DGIVEUP_MS=30000u -DFLIGHT_MS=18000u -DSETTLE_MS=120u -DWILD_MS=140u"
        env["BJ_OUT"] = OUT + "_emu"            # never overwrite the deck build
    subprocess.run(["sh", "tools/bjqueue/build.sh"], check=True, stdout=subprocess.DEVNULL, env=env)


def install(mem, rebuild=True, emu=False):
    if rebuild:
        build(emu)
    out = OUT + "_emu" if emu else OUT
    s = syms(f"{out}/bj.syms")
    img = open(f"{out}/bj.bin", "rb").read()
    base, end = s["bj_entry"], s["end"]
    for i in range(end - base):
        mem.w8(base + i, img[i] if i < len(img) else 0)
    assert mem.r32(POOL0) == STOCK0 and mem.r32(POOL1) == STOCK1, "range pools not stock"
    mem.w32(s["bj_prev"], mem.r32(HOOK_TOUCH))
    mem.w32(POOL0, s["bj_r0"])
    mem.w32(POOL1, s["bj_r1"])
    mem.w32(HOOK_TOUCH, base)
    return s


def emu(fix):
    os.environ.setdefault("XDJ_DECK_SOUND", "0")
    from emu.machine import Machine
    from emu import panl
    import perform_pads as PP
    import mysettings as MS
    POS, ROW, BPM = 0x0C0E6D18, 264, float(os.environ.get("BPM", "128"))
    GAP = int(os.environ.get("GAP", "50000000"))
    m = Machine.load(fix)
    mem, dev = m.mem, m.mem.dev
    PP.install(mem)
    mem.w8(MS.MSOFF, 0)
    s = install(mem, emu=True) if os.environ.get("NOBJ") != "1" else None
    run = lambda n: m.cpu.run(limit=n)            # noqa: E731
    pos = lambda: mem.r32(POS) / 150.0            # noqa: E731

    def tap(x, y, hold=30_000_000, after=GAP):
        dev.panel_frame = panl.build_frame(touch=(x, y)); run(hold)
        dev.panel_frame = panl.build_frame(); run(after)

    run(20_000_000)
    tap(709, 37, after=250_000_000)
    tap(PP.TAB_X + PP.TAB_W // 2, PP.TAB_Y[1] + PP.TAB_H // 2, after=150_000_000)
    p0 = pos(); run(1_000_000_000); rate = (pos() - p0) / 1_000_000_000
    import ctypes
    from emu import fastcpu
    lib = fastcpu.load_lib(); lib.core_watch_hits.restype = ctypes.c_uint64
    W = [0x08D4318E, 0x08D433B0, 0x08D3F396]          # handler, refused, accepted
    lib.core_set_watch(len(W), (ctypes.c_uint32 * len(W))(*W))
    hits = lambda: [int(lib.core_watch_hits(i)) for i in range(len(W))]   # noqa: E731
    ok = True
    blocks = ((2, 3, 32, 4), (2, 2, -32, 3), (2, 1, 16, 5),
              (2, 0, -16, 4), (2, 5, 64, 2), (2, 4, -64, 2), (1, 3, 8, 5))
    if os.environ.get("MIX"):           # 32 then 64 right away (64 lands in flight)
        blocks = (("mix", (2, 3, 32), (2, 5, 64)), ("mix", (2, 2, -32), (2, 4, -64)))
    if os.environ.get("ONLY64"):
        blocks = ((2, 5, 64, 1), (2, 5, 64, 1), (2, 4, -64, 2))
    blocks = blocks[int(os.environ.get("FROM", "0")):]
    for blk in blocks:
        if blk[0] == "mix":
            taps = [b for b in blk[1:]]
            page = taps[0][0]
        else:
            page, item, beats, n = blk
            taps = [(page, item, beats)] * n
        mem.w8(PP.PST + 1, page)
        run(20_000_000)
        n = len(taps); beats = sum(t[2] for t in taps) // n if blk[0] != "mix" else 64
        t0 = m.cpu.steps if hasattr(m.cpu, "steps") else None
        p0 = pos(); steps = 0; h0 = hits()
        for _pg, item, _b in taps:
            x = PP.ITEMS[item][0] + PP.ITEMS[item][1] // 2
            tap(x, ROW); steps += 30_000_000 + GAP
        settle = int(os.environ.get("SETTLE", "3000000000"))
        if os.environ.get("TRACE"):
            for _ in range(settle // 250_000_000):
                q = pos(); run(250_000_000); steps += 250_000_000
                print(f"    +{pos() - q - rate * 250_000_000:+6.2f}", end="", flush=True)
            print()
        else:
            run(settle); steps += settle                 # let the queue finish
        got = pos() - p0 - rate * steps
        want = sum(t[2] for t in taps) * 60.0 / BPM
        # after a jump that needs a reload the deck sometimes moves on by
        # exactly 1.00 s (seen on a plain jump without this module too): allow
        # that one step, never anything that looks like a lost/extra jump
        err = got - want
        good = abs(err) < 0.4 or abs(abs(err) - 1.0) < 0.1
        ok &= good
        print(f"{'+'.join(str(t[2]) for t in taps)} beats: moved {got:+7.2f} s, want {want:+7.2f}"
              + ("  ok" if good else "  WRONG")
              + "   handler/refused/accepted " + str([b - a for a, b in zip(h0, hits())]), flush=True)
    if s:
        print("refused", mem.r32(s["bj_refused"]), "retries", mem.r32(s["bj_retries"]),
              "landed", mem.r32(s["bj_landed"]), "dropped", mem.r32(s["bj_dropped"]))
    print("RESULT:", "PASS" if ok else "FAIL", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    if sys.argv[1:2] == ["emu"]:
        sys.exit(emu(sys.argv[2] if len(sys.argv) > 2 else "cache/user_icbto_playing.pkl"))
    print(__doc__)
