#!/usr/bin/env python3
"""fx_big_emu.py CASE [CASE..] -- EMULATOR ONLY: the big TOUCH FX engine
(tools/fx_big/fxe.c) inside the real DSP program, measured on the audio
output. Run `ctl` first (cached), then the cases, in parallel if you like.

The chip's top 768 KB is filled with full-scale noise before the install
(the deck's power-on state): any unwritten line that is read shows up as a
burst. SECS = seconds of audio (default 2.5). Snapshot: real DSP playing.
"""
import os
import sys
import time
sys.path[:0] = [".", "tools"]
os.environ["XDJ_DECK_SOUND"] = "0"
import numpy as np                       # noqa: E402
from emu.machine import Machine          # noqa: E402
import dsp_pitch_probe as P              # noqa: E402
import fx_dsp_emu as F                   # noqa: E402

SNAP = os.environ.get("SNAP", "cache/emu_dsp_playing7.pkl")
SECS = float(os.environ.get("SECS", "2.5"))
OUT = os.environ.get("FXE_OUT", "build/fxe")
TOP, STATE, STUB = 0xC1F40000, 0xC1F44000, 0xC005F4C0
MT = os.environ.get("MT", "1") == "1"            # MT=0: MASTER TEMPO off (fxe_rs, behind the resampler)
CTL = f"build/fxe/ctl_{os.path.basename(SNAP)}_{SECS}{'' if MT else '_mtoff'}.npz"
OFF = 0x00100000
OFFS = {}


def word(eff, x=0, y=0, depth=31, key=0, on=1):
    return 1 << 31 | on << 29 | eff << 26 | x << 18 | y << 10 | depth << 5 | (key & 31)


def eword(frames, fb, depth=31, key=0):
    return 1 << 31 | 1 << 29 | 3 << 26 | (frames // 16) << 14 | fb << 10 | depth << 5 | (key & 31)


def kword(cents, keep=0):
    return 3 << 30 | keep << 29 | (cents & 0xFFFF)


def rword(frames, up=31, key=0):
    return 1 << 31 | 1 << 29 | 6 << 26 | frames << 10 | up << 5 | (key & 31)


def install(d):
    """what the live installer does, on the emulated chip"""
    rng = np.random.default_rng(1)
    noise = rng.uniform(-1, 1, 0xC0000 // 4).astype("<f4").tobytes()
    buf, o = d.bus._ram(TOP)
    buf[o:o + len(noise)] = noise
    for base, name in ((TOP, "fxe.bin"), (STUB, "stub.bin")):
        b = open(f"{OUT}/{name}", "rb").read()
        for i in range(0, len(b), 4):
            d._store(base + i, int.from_bytes(b[i:i + 4].ljust(4, b"\0"), "little"))
    for a in range(STATE, STATE + 0x800, 4):
        d._store(a, 0)
    for a, old in ((0xC001CD40, 0x3356B828), (0xC001CD98, 0x0308C168),
                   (0xC001CE34, 0x01D6B828), (0xC001CE48, 0x0188C168)):
        c = STATE >> 16 if a in (0xC001CD98, 0xC001CE48) else STATE & 0xFFFF
        d._store(a, old & ~(0xFFFF << 7) | c << 7)
    assert d.bus.read(0xC0008AC0, 4) == 0x000E7910
    d._store(0xC0008AC0, F.branch_word(0x000E7910, 0xC0008AC0, STUB + 32))
    d._store(F.CALL, F.branch_word(d.bus.read(F.CALL, 4), F.CALL_FP, STUB))


def run(plan):
    """plan = [(seconds, word)]; None = engine not installed. -> audio Nx2, info"""
    m = Machine.load(SNAP)
    d, mem = m.mem.dev.dspemu, m.mem
    if MT: F.mt_on(m)
    if plan:
        install(d)
        mem.w16(F.SH_STORE, 0x0009)
        mem.w32(F.SH_SLOT, OFF)
    F.play(m, 0.3)
    c0, out = d.bus.read(0x11837CCC, 4), []
    y0, s0 = d.cpu.cycle, d.cpu.idle_skipped
    for secs, w in plan or [(SECS, None)]:
        if w is not None:
            mem.w32(F.SH_SLOT, w)
        out += list(F.play(m, secs, chunk=20_000_000))
    a = np.array(out, dtype=np.uint32).view(np.int32)
    a = (a[:len(a) // 2 * 2].reshape(-1, 2) >> 16).astype(float)
    i = {"pos": (d.bus.read(0x11837CCC, 4) - c0) & 0xFFFFFFFF, "err": d.error}
    i["busy"] = 1 - (d.cpu.idle_skipped - s0) / (d.cpu.cycle - y0)
    if plan:
        rd = lambda off: d.bus.read(STATE + off, 4)
        off = OFFS
        i.update({k: rd(v) for k, v in off.items()})
    return a, i


def xc(f, c, lag):
    """normalised correlation of f with c delayed by `lag`"""
    a, b = f[lag:], c[:len(c) - lag]
    return float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum() + 1e-9))


def best(f, c, lo, hi):
    n = 1 << (2 * len(c)).bit_length()
    r = np.fft.irfft(np.fft.rfft(f, n) * np.conj(np.fft.rfft(c, n)), n)[:hi]
    k = lo + int(np.argmax(r[lo:hi]))
    return k, xc(f, c, k)


rms = lambda v: float(np.sqrt(np.mean(v ** 2)))


def judge(case, a, i, c, ci):
    n = min(len(a), len(c))
    a, c = a[:n], c[:n]
    f, g = a.mean(1), c.mean(1)
    same = i["err"] is None and abs(i["pos"] - ci["pos"]) <= 2
    loud = max(np.abs(a[:, k]).max() for k in (0, 1))
    lvl = rms(a[:, 0]) / rms(c[:, 0]), rms(a[:, 1]) / rms(c[:, 1])
    sane = same and all(0.2 < v < 2.5 for v in lvl) and abs(lvl[0] - lvl[1]) < 0.35 * max(lvl)
    msg, ok = "", False
    if case == "off" or case == "idle":
        diff = float(np.abs(a - c).max())
        ok, msg = diff == 0, f"largest difference from stock {diff:.0f}"
    elif case.startswith("echo"):
        d = 15040
        k, r = best(f - 0.6 * g if case == "echo" else f, g, 2000, 40000)
        ok, msg = (abs(k - d) <= 24 and r > 0.3) if case == "echo" else True, f"repeat at {k} (want {d}), corr {r:.2f}"
        if case == "echokey":
            okp, st = pitch(g, f, 2)
            ok = okp
            msg += f", {st}"
        head = rms(f[6000:d - 600]) / rms(g[6000:d - 600])   # (90 ms = the chip's own latency) nothing but dry before the first repeat
        ok &= head < 0.75
        msg += f", before the first repeat {head:.2f} of dry (noise would raise it)"
    elif case.startswith("roll"):
        # repeats while held, and after the lift the track is exactly where it would have been
        h, d = int((1.5 if case == "rollslide" else 1.3) * P.FS), {"roll": 5168, "roll16": 1292}.get(case, 2584)
        lag = max(range(3000, 9000, 50), key=lambda k: 0 if np.abs(a[k:k + 50] - c[k:k + 50]).max() == 0 else 1)      # chip latency
        s0, e0 = (int(.75 * P.FS), int(1.05 * P.FS)) if case == "rollslide" else (int(.1 * P.FS) + d, h)
        r = float(np.corrcoef(f[s0 + d:e0], f[s0:e0 - d])[0, 1])
        diff = np.abs(f - g) > 40; last = int(np.flatnonzero(diff)[-1]) if diff.any() else -1
        back = (last - h) / P.FS * 1000
        j, k = np.abs(np.diff(a, axis=0)).max(), np.abs(np.diff(c, axis=0)).max()
        ok = r > .97 and rms(f[s0:e0] - g[s0:e0]) > 0.2 * rms(g[s0:e0]) and -20 < back < 250 and j < 1.5 * k
        msg = f"repeats every {d} frames: likeness {r:.3f}; same as the untouched track (the chip itself is ~190 ms behind) from {back:.0f} ms after the lift; largest step {j:.0f} (music {k:.0f})"
    elif case == "tail":
        h = int(1.2 * P.FS)
        lv = [rms(f[h + k * 11025:h + (k + 1) * 11025] - g[h + k * 11025:h + (k + 1) * 11025]) for k in range(int((n - h) / 11025))]
        ok = lv[1] > 50 and lv[-1] < 0.35 * lv[1]
        msg = "added sound per 1/4 s after letting go: " + " ".join(f"{v:.0f}" for v in lv)
    elif case == "tailend":
        e = np.abs(a[-11025:] - c[-11025:]).max()
        ok, msg = e == 0, f"last 1/4 s differs from stock by {e:.0f} (want 0)"
    elif case == "switch":
        # quick changes between all of them: no burst, no jump bigger than music makes
        j, k = np.abs(np.diff(a, axis=0)).max(), np.abs(np.diff(c, axis=0)).max()
        ok, msg = lvl[0] < 1.6 and j < 1.5 * k and np.abs(a[-2000:] - c[-2000:]).max() < 32000, f"largest step {j:.0f} (stock music {k:.0f})"
    elif case == "flanger":
        q, lags = n // 4, []
        for k in range(4):
            lags.append(best(f[k * q:(k + 1) * q] - 0.76 * g[k * q:(k + 1) * q], g[k * q:(k + 1) * q], 20, 400)[0])
        ok = all(25 <= v <= 340 for v in lags) and max(lags) - min(lags) > 15
        msg = f"delay per quarter {lags} frames"
    elif case.startswith("reverb"):
        r = xc(f, g, 0)
        w = float(np.corrcoef(a[:, 0], a[:, 1])[0, 1])
        fb = float(np.corrcoef(F.bands(f), F.bands(g))[0, 1])
        ok = 0.05 < r < 0.93 and fb > 0.6
        msg = f"likeness to dry {r:.2f}, tone match {fb:.2f}, left/right likeness {w:.2f} (dry {np.corrcoef(c[:, 0], c[:, 1])[0, 1]:.2f})"
    elif case == "filter":
        r = F.hi_ratio(f) / F.hi_ratio(g)
        ok, msg = r < 0.3, f">4k {r * 100:.0f} % of dry"
    elif case == "crush":
        r = float(np.corrcoef(F.bands(f), F.bands(g))[0, 1])
        ok, msg = rms(f - g) / rms(g) > 0.05, f"changed by {rms(f - g) / rms(g):.2f}, tone match {r:.2f}"
    elif case == "gate":
        dm, _ = F.env_mod(f)
        e = np.sqrt([np.mean(f[k:k + 128] ** 2) for k in range(8000, n - 128, 128)])
        s = np.abs(np.fft.rfft((e - e.mean()) * np.hanning(len(e)), 65536))
        q = np.fft.rfftfreq(65536, 128 / P.FS)
        hz = q[(q > 5)][np.argmax(s[q > 5])]
        ok, msg = dm > 0.7 and abs(hz - 10.42) < 0.4, f"depth {dm:.2f} at {hz:.2f} Hz (want 10.42)"
    elif case == "keyreset":
        r = float(np.array([i["pk"]], "<u4").view("<f4")[0])
        ok, msg = r == 0 and np.abs(a[-6000:] - c[-6000:]).max() < 20000, f"ratio left after RESET {r:.5f} (want 0 = none), cents {i['cents']}"
    elif case.startswith(("key", "pitch")):
        n2 = {"key+2": 2, "key-3": -3, "pitch+6": 6, "keyfine": 1.02, "keykeep": 1.5}[case]
        ok, msg = pitch(g, f, n2)
        if "pk" in i and MT and case != "pitch+6":
            r = float(np.array([i["pk"]], "<u4").view("<f4")[0])
            ok &= abs(r / 2 ** (n2 / 12) - 1) < 1e-4
            msg += f", ratio {r:.5f} (want {2 ** (n2 / 12):.5f})"
    print(f"[{case}] {msg}; level {lvl[0]:.2f}/{lvl[1]:.2f}, peak {loud:.0f}, position {i['pos']}/{ci['pos']}, err {i['err']}"
          f"\n   own cost: avg {i.get('tsum', 0) / max(1, i.get('tn', 1)):.0f}, worst {i.get('tmax')} chip cycles per block"
          f" (no memory waits in the emulator), kept frames {i.get('carry')}, dropped {i.get('drop')}, blocks {i.get('calls')}, chip busy {i.get('busy', 0) * 100:.1f} %, stack {i.get('sp', 0):#x}", flush=True)
    return ok and sane


def pitch(g, f, want):
    """the proven log-spectrum pitch meter (tools/dsp_pitch_probe.py)"""
    r = P.pitch_shift(f, g)
    st = float(r[0] if isinstance(r, (tuple, list)) else r)
    return abs(st - want) < 0.26, f"pitch {st:+.2f} semitones (want {want:+})"


CASES = {
    "off": [(SECS, OFF)], "idle": [(SECS, 1 << 31)],
    "echo": [(SECS, eword(15040, 8))],
    "echokey": [(SECS, eword(15040, 8, key=2))],
    "tail": [(1.2, eword(7520, 7)), (SECS - 1.2, 1 << 31)],
    "tailend": [(0.4, eword(3200, 3)), (SECS - 0.4, 1 << 31)],
    "switch": [(0.1, w) for w in (eword(7520, 9), word(7, 200, 200), word(0, 60, 220), word(4, 200, 255), 1 << 31,
                                  word(2, 200, 255), eword(1200, 14), word(7, 90, 20), word(1, 30, 40), word(4, 20, 90), eword(60000, 15),
                                  eword(3200, 15), word(7, 255, 255, key=3), 1 << 31, word(3, 255, 255), word(5, 30), word(6, 90, 90), OFF,
                                  word(7, 100, 100), 1 << 31, word(2, 10, 200), eword(16, 4), word(0, 255, 0), word(4, 255, 255), 1 << 31)],
    "roll": [(1.3, rword(5168)), (SECS - 1.3, 1 << 31)],                 # 1/4 beat at 128
    "roll16": [(1.3, rword(1292)), (SECS - 1.3, 1 << 31)],
    "rollslide": [(0.6, rword(5168)), (0.5, rword(2584)), (0.4, rword(20672)), (SECS - 1.5, 1 << 31)],
    "flanger": [(SECS, word(4, 60, 200))],
    "reverb": [(SECS, word(7, 160, 140))],
    "reverbmax": [(SECS, word(7, 255, 255))],
    "filter": [(SECS, word(0, 40, 200))], "crush": [(SECS, word(1, 60, 50))],
    "gate": [(SECS, word(2, 120, 220))],
    "keyfine": [(SECS, kword(102))],
    # +0.30, then RESET (an effect word without an effect, key 0): nothing may stay behind
    "keyreset": [(0.5, kword(30)), (SECS - 0.5, 1 << 31)],
    # a held (soft) filter keeps running while the key moves under it by the short "key only" word
    "keykeep": [(0.1, word(0, 200, 128, 8, key=0)), (0.08, kword(150, 1)), (SECS - 0.18, word(0, 200, 128, 8, key=2))],
    "key+2": [(SECS, word(0, key=2, on=0))], "pitch+6": [(SECS, word(5, 190))], "key-3": [(SECS, word(0, key=-3, on=0))],
}


def main():
    # field offsets from the struct (32-bit words): see struct eng
    L = {}
    base = 8 * 32 * 2 + 8 * 3
    for k in ("have", "cur", "word", "pk", "pphi", "pkinv"):
        L[k] = base; base += 4
    hot = 4 * (8 + 2 + 3 + 2 + 6 + 12 + 4 + 2 + 3 + 2 + 4) + 2 * 8 + 8
    base += hot
    for k in ("calls", "tmax", "tsum", "tn", "carry", "drop", "idle", "sp"):
        L[k] = base; base += 4
    for k in ("cents", "eword", "rcalls"):
        L[k] = base; base += 4
    OFFS.update(L)
    bad = 0
    for case in sys.argv[1:]:
        t = time.time()
        if case == "ctl":
            a, i = run(None)
            np.savez(CTL, a=a, pos=i["pos"])
            print(f"[ctl] {len(a) / P.FS:.2f} s, position {i['pos']}, err {i['err']} [{time.time() - t:.0f}s]")
            continue
        z = np.load(CTL)
        if os.environ.get("REJUDGE"):
            a, i = np.load(f"{OUT}/{case}.npy").astype(float), {"pos": int(z["pos"]), "err": None}
        else:
            a, i = run(CASES[case])
        np.save(f"{OUT}/{case}.npy", a.astype("<i2"))
        ok = judge(case, a, i, z["a"], {"pos": int(z["pos"])})
        print(f"   RESULT {case}: {'PASS' if ok else 'FAIL'} [{time.time() - t:.0f}s]", flush=True)
        bad += not ok
    return bad


if __name__ == "__main__":
    sys.exit(main())
