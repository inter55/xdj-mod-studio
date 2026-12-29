#!/usr/bin/env python3
"""touchfx_key_e2e.py -- EMULATOR ONLY, end to end on the REAL audio chip:
live key shift and TOUCH FX together (1.4 combined engine, tools/fx_dsp/fx.c
FX_KEY; tools/touchfx/tfx.c is the only writer of the word, the PERFORM
KEY SHIFT tab only steps the key).

    .venv/bin/python tools/touchfx_key_e2e.py [SNAP]

SNAP (default cache/emu_fxkey_playing.pkl) = the real DSP playing a track
with the COMBINED engine hot-installed the deck way:
    KSH_DIR=build/fx KSH_PAYLOAD=fx.bin OUT=cache/emu_fxkey_installed.pkl \\
      .venv/bin/python tools/keyshift_hot_emu.py
    STICK=cache/stick7.img PUSHES=7 NOPLAY=1 \\
      SAVE_PLAYING=cache/emu_fxkey_playing.pkl \\
      .venv/bin/python tools/dsp_play_test.py cache/emu_fxkey_installed.pkl

Three runs from the same snapshot (the emulator is deterministic enough
that the same steps give the same music at the same moment):
  ctl    PERFORM open, nothing else
  key    KEY SHIFT tab, [>] twice (+2), TOUCH FX panel CLOSED
  keyfx  as key, then open TOUCH FX and hold a finger low-left (FILTER)
PASS = key is +2.0 semitones (+-0.25) above ctl with the play position
advancing at ctl's rate; keyfx keeps the key bits in the mailbox word and
its >4 kHz energy is < 30 % of key's; both channels alive; no DSP error.
"""
import os
import sys
import time
sys.path[:0] = [".", "tools"]
import numpy as np                       # noqa: E402
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
import perform_pads as PP                # noqa: E402
import touchfx as TF                     # noqa: E402
import fx_dsp_emu as F                   # noqa: E402
import dsp_pitch_probe as P              # noqa: E402

BD8 = 0x11837BD8
POSW = 0x11837CCC
CALL_NEW = 0x00ACEC10                    # engine branch at 0xC0008D64


def scenario(snap, kind, secs):
    t0 = time.time()
    m = Machine.load(snap)
    mem, c, d = m.mem, m.cpu, m.mem.dev.dspemu
    assert d is not None, "snapshot has no real DSP"
    info = {"engine": d.bus.read(0xC0008D64, 4) == CALL_NEW}

    def run(n, frame=None):
        mem.dev.panel_frame = frame or panl.build_frame()
        c.run(limit=n)

    MT = os.environ.get("MT", "1") == "1"         # MT=0: MASTER TEMPO off (2026-12-28; echo kinds only)
    if MT:
        F.mt_on(m)
    info["mt"] = (mem.r8(TF.MTW) == 1) == MT
    PP.install(mem, PP.featbits(fxword=True))     # TOUCH FX owns the word
    s = TF.install(mem)
    mem.w16(TF.NOPSITE, 0x0009)

    def v(name):
        return mem.r32(s[name])

    def last():
        n = v("tfx_logn")
        return mem.r32(s["tfx_log"] + 4 * ((n - 1) & 31)) if n else 0

    def press(xy, n=4):
        want = 1 << 31 | (xy[0] & 0x7FFF) << 16 | xy[1]
        k = 0
        for _ in range(300):
            run(250_000, panl.build_frame(touch=xy))
            if last() == want:
                k += 1
                if k >= n:
                    return True
        return False

    def lift():
        for _ in range(300):
            run(250_000)
            if v("tfx_logn") and not last() >> 31:
                break
        run(500_000)

    def tap(xy):
        r = press(xy)
        lift()
        return r

    for _ in range(3):                             # PERFORM (native touch)
        if mem.r32(PP.MODEW) == 7:
            break
        run(3_000_000, panl.build_frame(touch=(705, 37)))
        run(8_000_000)
    info["perform"] = mem.r32(PP.MODEW) == 7
    hold = None
    if kind in ("key", "keyfx"):
        import vredirect as VR
        mem.w32(VR.VTBL + 8, 0)                    # no version file loaded
        kr = (PP.KSR[0] + PP.KSR[2] // 2, PP.KSR[1] + PP.KSR[3] // 2)
        tap((16 + 46, PP.TAB_Y[2] + 7))            # KEY SHIFT tab
        info["ks_tab"] = mem.r8(PP.PST + 2) == 2
        tap(kr)
        tap(kr)
        run(6_000_000)
        info["rtkey"] = mem.r8(PP.RTKEY)
    if kind == "finekey":                          # +1, tab again (0.10), [>] five times
        import vredirect as VR
        mem.w32(VR.VTBL + 8, 0)
        kr, kt = (PP.KSR[0] + PP.KSR[2] // 2, PP.KSR[1] + PP.KSR[3] // 2), (16 + 46, PP.TAB_Y[2] + 7)
        tap(kt); tap(kr); run(6_000_000); tap(kt)
        for _ in range(5):
            tap(kr)
        run(6_000_000)
        f = v("tfx_fine"); info["cents"] = mem.r8(PP.RTKEY) * 100 + (f - (1 << 32) if f >> 31 else f)
    if kind == "keyfx":
        tap(TF.TAB)
        info["panel"] = v("tfx_mode") == 1
        hold = (TF.PAD[0] + 20, TF.PAD[3] - 30)
        info["finger"] = press(hold)
    if kind in ("echo", "ctlecho"):                # ECHO, column 1/2 beat, then let go
        tap(TF.TAB)
        info["panel"] = v("tfx_mode") == 1
        tap((TF.RX + TF.GB_DX + TF.GB_W // 2, TF.GB_Y0 + TF.GB_DY + TF.GB_H // 2))
        info["eff"] = v("tfx_eff")
        # same touches in both runs, so the music is at the same place; the
        # control run's first extra tap switches FX ON off
        blank = (TF.PAD[2] + 12, TF.PAD[1] + 100)
        tap((TF.RX + TF.BTN_W // 2, TF.BTN_Y + TF.BTN_H // 2) if kind == "ctlecho" else blank)
        hold = (TF.PAD[0] + 5 * (TF.PAD[2] - TF.PAD[0]) // 12, 180)
        info["finger"] = press(hold)
        info["d"] = ((mem.r32(TF.KEYWORD) >> 14) & 0xFFF) * 16
        info["bpm"] = mem.r16(0x09D24692) / 100
    # settle, then record from the same emulated moment in every run
    run(40_000_000, panl.build_frame(touch=hold) if hold else None)
    n0 = len(d.asp1.out)
    p0 = d.bus.read(POSW, 4)
    steps = int(secs * P.SH_STEPS_PER_S)
    bd = set()
    while steps > 0:
        k = min(steps, 50_000_000)
        run(k, panl.build_frame(touch=hold) if hold else None)
        bd.add(d.bus.read(BD8, 4))
        steps -= k
        if kind in ("echo", "ctlecho") and hold and steps < secs * P.SH_STEPS_PER_S * 0.4:
            lift()                                 # the last 40 %: only the tail
            hold = None
            info["cut"] = (len(d.asp1.out) - n0) // 2
    a = np.array(d.asp1.out[n0:], dtype=np.uint32).view(np.int32)
    a = (a[: len(a) // 2 * 2].reshape(-1, 2) >> 16).astype(float)
    info.update(
        audio=a, pos=(d.bus.read(POSW, 4) - p0) & 0xFFFFFFFF, bd8=bd,
        word=mem.r32(TF.KEYWORD), err=d.error,
        rms=tuple(float(np.sqrt(np.mean(a[:, k] ** 2))) for k in (0, 1)))
    print(f"[{kind}] {len(a) / P.FS:.2f}s out, play +{info['pos']} blocks, "
          f"word {info['word']:#010x}, BD8 {sorted(hex(x) for x in bd)}, "
          f"rms L/R {info['rms'][0]:.0f}/{info['rms'][1]:.0f} "
          f"[{time.time() - t0:.0f}s]", flush=True)
    return info


def main():
    snap = sys.argv[1] if len(sys.argv) > 1 else "cache/emu_fxbig_playing.pkl"
    secs = float(os.environ.get("SECS", "2.5"))
    r = {k: scenario(snap, k, secs) for k in (os.environ.get("KINDS") or "ctl,key,keyfx,ctlecho,echo").split(",")}
    ok = True

    def chk(label, good):
        nonlocal ok
        print(("  ok   " if good else "CHECK FAIL: ") + label, flush=True)
        ok &= bool(good)

    c = r.get("ctl") or r["ctlecho"]
    if "echo" in r:
        c = r["ctlecho"]
        e = r["echo"]
        # the two runs can start a few blocks apart (a touch waits until the panel
        # saw it): line them up on the music itself first
        A, B = e["audio"].mean(1), c["audio"].mean(1)
        z = 1 << 18
        cc = np.fft.irfft(np.fft.rfft(A, z) * np.conj(np.fft.rfft(B, z)), z)
        lag = int(np.argmax(cc)); lag -= z * (lag > z // 2)
        print(f"  echo run starts {-lag} frames later than its control", flush=True)
        if lag > 0: e["audio"] = e["audio"][lag:]; e["cut"] -= lag
        elif lag < 0: c["audio"] = c["audio"][-lag:]
        n = min(e["cut"], len(c["audio"]))
        f, g = e["audio"][:n].mean(1), c["audio"][:n].mean(1)
        want = 44100 * 30 / e["bpm"]
        x = [float((f[q:] * g[:n - q]).sum() / np.sqrt((f[q:] ** 2).sum() * (g[:n - q] ** 2).sum()))
             for q in range(int(want) - 40, int(want) + 41)]
        at = int(want) - 40 + int(np.argmax(x))
        chk(f"ECHO by finger: 1/2 beat at {e['bpm']} BPM = {want:.0f} frames, word {e['d']}, heard at {at} "
            f"(corr {max(x):.2f})", e["eff"] == 3 and abs(e["d"] - want) <= 16 and abs(at - want) <= 24 and max(x) > 0.2)
        m2 = min(len(e["audio"]), len(c["audio"]))
        q = slice(n + 6000, min(n + 14000, m2))
        t = np.sqrt(np.mean((e["audio"][q] - c["audio"][q]) ** 2)) / np.sqrt(np.mean(c["audio"][q] ** 2))
        chk(f"echo rings on after the finger lifts ({t:.2f} of the music)", 0.05 < t < 1.3)
        chk("echo: position, no error", e["err"] is None and abs(e["pos"] - c["pos"]) <= 3)
    chk("MASTER TEMPO as asked", all(x["mt"] for x in r.values()))
    if "finekey" in r:
        k = r["finekey"]
        chk(f"fine key by touch: {k['cents']} cents, word {k['word']:#x}", k["cents"] == 150 and k["word"] == 0xC0000000 | 150)
        sh = P.pitch_shift(k["audio"].mean(1), r["ctl"]["audio"].mean(1))
        chk(f"fine key: pitch {sh:+.2f} st (want +1.50)", abs(sh - 1.5) <= 0.2)
        chk("fine key: tempo kept", abs(k["pos"] - r["ctl"]["pos"]) <= 3 and k["err"] is None)
    if "key" not in r or "keyfx" not in r:
        print("RESULT:", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    k, kf, c = r["key"], r["keyfx"], r["ctl"]
    chk("combined engine live in the DSP", c["engine"])
    chk("MASTER TEMPO on, PERFORM open", all(x["mt"] and x["perform"] for x in r.values()))
    chk(f"KEY SHIFT tab stepped the key to +2 ({k.get('rtkey')})",
        k.get("ks_tab") and k.get("rtkey") == 2)
    chk(f"key-only word {k['word']:#x} == 0x80000002", k["word"] == 0x80000002)
    chk("mailbox carried the key word", 0x80000002 in k["bd8"])
    sh = P.pitch_shift(k["audio"].mean(1), c["audio"].mean(1))
    chk(f"key: pitch {sh:+.2f} st vs control (want +2.00)", abs(sh - 2.0) <= 0.25)
    chk(f"key: tempo kept, play position +{k['pos']} vs +{c['pos']}",
        abs(k["pos"] - c["pos"]) <= max(2, c["pos"] * 0.03))
    chk("keyfx: panel open + finger on the pad", kf.get("panel") and kf.get("finger"))
    wf = kf["word"]
    chk(f"keyfx: word {wf:#x} = effect on + key +2",
        wf >> 31 and (wf >> 29) & 1 and (wf & 31) == 2)
    hk, hf = F.hi_ratio(k["audio"].mean(1)), F.hi_ratio(kf["audio"].mean(1))
    chk(f"keyfx: filter audible, >4k {hf / hk * 100:.0f}% of key-only (< 30%)",
        hf < 0.30 * hk)
    chk(f"keyfx: tempo kept, play position +{kf['pos']} vs +{c['pos']}",
        abs(kf["pos"] - c["pos"]) <= max(2, c["pos"] * 0.03))
    chk("both channels alive", min(min(x["rms"]) for x in r.values()) > 50)
    chk("DSP no error", all(x["err"] is None for x in r.values()))
    print("RESULT:", "PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
