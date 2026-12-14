#!/usr/bin/env python3
"""phasemeter_jitter_test.py -- is the ORANGE (linked master) row of the
Type 1 phase meter smooth when the link is noisy? Emulator only.

Report 2026-11-24 (1.2, installed by USB stick): "Phase meter 1 is choppy
and stuttering when linked". Two legs, both with THIS deck paused:

  jitter: one master at 120 BPM whose bar byte arrives LATE by a random
          0..JIT ms each beat (link delivery + our own frame rate). The red
          downbeat should glide left at a constant speed; we fit a straight
          line to its position over time and report how far it strays.
  two:    both link mirrors cycling at 120 BPM, half a beat apart (two
          players). The row must stay on ONE of them, not flip every beat.

Limits: with a perfect link the emulator's own frame rate already gives
~2.7 px off the line / ~4.9 px steps; the gate allows 5.0 / 6.5. Measured
2026-11-24: old build 6.2 / 9.9 px (jitter) and 10.8 / 18.0 px (two
players) = FAIL; this build 4.0 / 5.9 and 2.6 / 4.9 = PASS.

PM_DIR=build/phasemeter_old runs the same test on another build (A/B).
"""
import os
import random
os.environ.setdefault("XDJ_HLE_DSP", "1")
import sys
sys.path[:0] = [".", "tools"]
import numpy as np
from emu.machine import Machine
import phasemeter_test as PT
from ghosttap_emu import FB_W

SYS_MS = 0x0B704A80
MST = (0x0A8D042E, 0x0A8BE662)
OY = 124
JIT = int(os.environ.get("JIT", "150"))
DIR = os.environ.get("PM_DIR", PT.OUT)
PERIOD = 500
PX_BAR = 4 * (PT.X1 - PT.X0) / 8          # px between two downbeats


def syms():
    out = {}
    for line in open(f"{DIR}/pm.syms"):
        a, _, n = line.split()
        out[n.lstrip("_")] = int(a, 16)
    return out


def reds(m):
    reg = m.mem.dev.reg
    base = sum(reg.get(0xFE940430 + i, 0) << (8 * i) for i in range(4))
    idx = 1 if (base & 0x1FFFFFFF) == 0x0E83B800 else 0
    buf = bytes(m.mem.fb[idx])
    if not any(buf[::97]):
        buf = bytes(m.mem.fb[1 - idx])
    a = np.frombuffer(buf, dtype="<u2").reshape(-1, FB_W)[OY - 5]
    r, g, b = (a >> 11) & 31, (a >> 5) & 63, a & 31
    xs = [x for x in range(PT.X0, PT.X1 + 1)
          if r[x] > 22 and g[x] < 22 and b[x] < 12]
    return [x for x in xs if x + 1 not in xs]      # 2 px wide: right column


def main():
    if DIR == PT.OUT:
        PT.build()
    s = syms()
    base = s["pm_entry"]
    img = open(f"{DIR}/pm.bin", "rb").read()
    m = Machine.load("cache/emu_track_loaded.pkl")
    mem, c = m.mem, m.cpu
    for i, b in enumerate(img):
        mem.w8(base + i, b)
    mem.w32(s["pm_prev"], mem.r32(PT.HOOK))
    mem.w8(s["pm_mode"], 1)
    mem.w32(PT.HOOK, base)
    PT.install_grid(mem)
    mem.w32(PT.PREVIEW, mem.r32(PT.PREVIEW) ^ 1)
    mem.w32(PT.MODE, 3)                          # THIS deck paused
    for a in MST:
        mem.w8(a, 0)
    mem.w32(0x0A8BE5E8, 1)                       # we are player 1,
    mem.w8(0x0A8D0150 + 2 * 0x11C + 0x89, 0xC4)  # player 2 plays (not master)
    c.run(limit=20_000_000)

    def now():
        return mem.r32(SYS_MS)

    def run_to(ms):
        while (now() - ms) & 0x80000000:
            c.run(limit=100_000)

    rnd = random.Random(7)

    def play(beats, offsets, sample_from, jit):
        """beats on each mirror (offset ms), sample red x every 20 ms"""
        t0 = now() + 50
        ev = []                                  # (time, mirror, bar)
        for k, off in enumerate(offsets):
            if off is None:
                continue
            for n in range(beats):
                late = rnd.randint(0, jit) if jit else 0
                ev.append((t0 + off + n * PERIOD + late, k, n % 4 + 1))
        ev.sort()
        samples = []
        t, end = t0, t0 + beats * PERIOD
        while t < end:
            while ev and ev[0][0] <= t:
                _, k, bar = ev.pop(0)
                mem.w8(MST[k], bar)
            run_to(t)
            if t >= t0 + sample_from:
                samples.append((t, reds(m)))
            t += 20
        return samples

    def wobble(samples):
        """unwrapped downbeat phase vs time: residual from a straight line"""
        ts, ph = [], []
        for t, xs in samples:
            if not xs:
                continue
            p = (xs[0] - PT.CX) % PX_BAR
            if ph:                                 # unwrap
                while p - ph[-1] > PX_BAR / 2:
                    p -= PX_BAR
                while ph[-1] - p > PX_BAR / 2:
                    p += PX_BAR
            ts.append(t)
            ph.append(p)
        if len(ts) < 20:
            return None, None, len(ts)
        ts, ph = np.array(ts, float), np.array(ph, float)
        k, b = np.polyfit(ts, ph, 1)
        res = ph - (k * ts + b)
        steps = np.abs(np.diff(ph) - k * np.diff(ts))
        return float(np.abs(res).max()), float(steps.max()), len(ts)

    ok = True
    # leg 1: one noisy master
    smp = play(24, (0, None), 8 * PERIOD, JIT)
    dev, step, n = wobble(smp)
    rl = mem.r32(s["pm_mrelock"]) if "pm_mrelock" in s else "?"
    print(f"[{DIR}] jitter 0..{JIT} ms: {n} samples, off the straight line "
          f"max {dev:.1f} px, biggest single jump {step:.1f} px, relocks {rl}")
    ok &= dev is not None and dev <= 5.0 and step <= 6.5
    # leg 2: two players a quarter bar apart, both cycling
    flips0 = mem.r32(s["pm_mflip"]) if "pm_mflip" in s else None
    smp = play(16, (0, PERIOD // 2), 6 * PERIOD, 0)
    dev2, step2, n2 = wobble(smp)
    flips = (mem.r32(s["pm_mflip"]) - flips0) if flips0 is not None else "?"
    print(f"[{DIR}] two players: {n2} samples, off the line max {dev2:.1f} px, "
          f"biggest jump {step2:.1f} px, row switched player {flips} times")
    ok &= dev2 is not None and dev2 <= 5.0 and step2 <= 6.5
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
