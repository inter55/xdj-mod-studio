#!/usr/bin/env python3
"""viewengine_beatlines_test.py LOOK... -- every beat of the track has its line on
the big waveform, at every zoom step, and lines are long enough to see (2.1.1
report: 3000 look, "beat grid hardly visible"; every third beat had none)."""
import os, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
import struct                                # noqa: E402
from emu.machine import Machine              # noqa: E402
from emu import panl                         # noqa: E402
import emuinst, repro_freeze as RF           # noqa: E402,E401
bad = []
RING, CNT, TAB, ZOOM = 0x09A40000, 0x0BA3C05C, 0x0BA3C060, 0x0C0E6BCC


def nm(name):
    import subprocess
    for x in subprocess.run(["work/sh-tools/bin/sh-elf-nm", os.environ.get("ELF", "build/viewengine/ve.elf")],
                            capture_output=True, text=True).stdout.splitlines():
        x = x.split()
        if x[-1] == "_" + name: return int(x[0], 16)


def one(look):
    m = Machine.load("cache/user_icbto_playing.pkl"); mem = m.mem
    RF.install(m, {"core"}); s = emuinst.install(mem, look); m.cpu.run(limit=int(80e6))
    b = mem.r32(s["ve_blob"]); w = b + mem.r32(b + 32)
    raw = bytes(mem.r8(w + i) for i in range(48))
    x0, y0, x1, y1, ph, ppx = struct.unpack("<4hHH", raw[:12]); pal = struct.unpack("<12H", raw[16:40])
    vw, full = x1 - x0, y1 - y0; st = (2 * vw + 7) & ~7; sh = 0       # = ve.c wv_st / wv_sh
    while sh < 3 and (2 * st * full >> sh) > 0xA0000: sh += 1
    beats = [(mem.r32(TAB + 8 * i), mem.r32(TAB + 8 * i + 4)) for i in range(mem.r32(CNT))]
    for want in range(5):
        for _ in range(12):                            # the knob, one click at a time
            d = want - mem.r32(ZOOM)
            if not d: break
            mem.w16(panl.ROTARY_COUNTER, (mem.r16(panl.ROTARY_COUNTER) + (1 if d > 0 else -1)) & 0xFFFF); m.cpu.run(limit=int(24e6))
        m.cpu.run(limit=int(30e6)); z = mem.r32(nm("wv_zoom"))
        if z != want: bad.append(f"{look}: knob did not reach zoom {want}"); print("BAD", bad[-1]); continue
        px = ppx >> (z - 2) if z > 2 else ppx << (2 - z)
        a0 = struct.unpack("<i", struct.pack("<I", mem.r32(nm("rg_a0"))))[0]; play = mem.r32(nm("rg_play"))
        cues = [mem.r32(nm('qc') + 4 * i) for i in range(mem.r32(nm('qc_n')))]
        n = [0, 0]; miss = 0; short = 0
        for ms, bar in beats:
            e = -(-ms * 3 // 20)                       # first 1/150 s entry at or after the beat
            a = [c for c in range((e << 8) // px - 2, (e << 8) // px + 3)]
            if a[0] < max(a0, 0) or a[-1] >= a0 + vw or abs(a[2] - play) < 5: continue
            if any(-3 <= a[2] - q <= 9 for q in cues): continue      # a hot cue's flag lies over it
            c = pal[8] if bar == 1 else pal[7]
            best = max(sum(mem.r16(RING + 2 * (y * st + q % vw)) == c for y in range(24)) for q in a)
            n[bar == 1] += 1
            if best < (15 if bar == 1 else 10) >> sh: print('    ', look, z, 'beat', ms, 'bar', bar, 'col', a[2] - a0, 'px', best)
            miss += best == 0; short += best < (15 if bar == 1 else 10) >> sh
        ok = n[0] + n[1] > 2 and not miss and not short
        print("ok " if ok else "BAD", look, f"zoom {z}: {n[0]} beats + {n[1]} bars on screen, {miss} without a line, {short} short", flush=True)
        if not ok: bad.append(f"{look} zoom {z}")


for v in sys.argv[1:]: one(v)
print("RESULT:", "FAIL " + "; ".join(bad) if bad else "PASS")
sys.exit(bool(bad))
