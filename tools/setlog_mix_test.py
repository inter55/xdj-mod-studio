#!/usr/bin/env python3
"""setlog_mix_test.py -- a recording of the mix, lined up with the decks: a made-up set (two decks, real
tracks, 6 min), its mix with EQ moves, a limiter, noise and a clock that runs off by a known amount."""
import os, struct, sys, tempfile
import numpy as np
sys.path[:0] = [".", "tools"]
import setlog as L                       # noqa: E402
STICK = "cache/setrec_stick"


def main():
    lib = L.library(STICK); ids = [i for i, t in lib.items() if 200 < t["dur"] < 420 and os.path.exists(t["file"])][:3]
    ev, t = [(1000, L.HEAD, 0, 2, 0x31525358, 0), (1001, L.ME, 0, 0, 1, 0)], 2.
    for n, i in enumerate(ids):
        pl, s = n % 2 * 2, 1 + (n - 1) * .013; ev.append((int(t * 1000), L.TRACK if pl else L.TRACK, 0, 0x300, i, int(lib[i]["dur"] * 150)) if not pl else (int(t * 1000), L.TRACK, pl, 0x300, i, 1))
        for k in range(150):
            ms = int((t + .5 + k) * 1000); pos = int((20 + k * s) * 1000); sp = int(s * (1 << 20))
            ev.append((ms, L.POS, 0, 1, pos, sp) if not pl else (ms, L.PEER, pl, ms & 0xFFFF, 1 << 27 | (k == 0) << 28 | pos, sp | 1 << 24))
        t += 105
    ev.sort(key=lambda e: e[0]); raw = b"".join(struct.pack("<IBBHII", *e) for e in ev); ok = True
    for ppm, start in ((0, 7.4321), (73, 7.4321), (-140, -3.21)):
        with tempfile.TemporaryDirectory() as d:
            say = []; cs, pl, bpm, T0 = L.make(raw, STICK, d + "/a", log=lambda *a: None)
            y = [L.decode_wav(f"{d}/a/{n}.wav") for _, n in pl]; n = min(map(len, y)); tt = np.arange(n) / L.FS
            m = sum(q[:n] * (.35 + .3 * np.sin(tt / (9 + 5 * i) + i))[:, None] for i, q in enumerate(y)).astype(np.float32)
            m = m - .7 * np.concatenate([m[:1] * 0, m[:-1]]) * (np.sin(tt / 20) > 0)[:, None]                    # the lows out for a while
            m = np.tanh(2.2 * m) + np.random.default_rng(1).normal(0, .003, m.shape).astype(np.float32)
            a = start * L.FS; c = 1 + ppm * 1e-6; k = np.arange(int((n - max(a, 0)) / c) - 100) * c + a         # sample k of the recording = this place of ours
            rec = np.stack([np.interp(k, np.arange(n), m[:, q], left=0) for q in (0, 1)], 1).astype(np.float32); L.wav(d + "/rec.wav", rec)
            L.make(raw, STICK, d + "/b", mix=d + "/rec.wav", log=say.append, wavs=False); s = next(x for x in say if x.startswith("Recording"))
            at, dr = float(s.split("starts ")[1].split(" s")[0]), float(s.split("clock was ")[1].split(" ppm")[0]) if "clock was" in s else 0.
            e = [1000 * (at + x * (1 + dr * 1e-6) - start - x * c) for x in (0, len(rec) / L.FS)]; good = max(map(abs, e)) < 3; ok &= good
            print("  ok  " if good else "FAIL  ", f"clock {ppm:+d} ppm, start {start:+.4f} s: {s} -> off {e[0]:+.1f} ms at the start, {e[1]:+.1f} ms at the end", flush=True)
            if ppm == 73:                                 # some other music must be refused
                o = L.decode(next(t["file"] for i, t in lib.items() if i not in ids and 200 < t["dur"] < 420 and os.path.exists(t["file"]))); L.wav(d + "/other.wav", o)
                say.clear(); L.make(raw, STICK, d + "/c", mix=d + "/other.wav", log=say.append, wavs=False); good = any("left out" in x for x in say); ok &= good
                print("  ok  " if good else "FAIL  ", "another set's recording is refused", [x for x in say if "ecording" in x], flush=True)
    print("RESULT:", "PASS" if ok else "FAIL"); return not ok


if __name__ == "__main__":
    sys.exit(main())
