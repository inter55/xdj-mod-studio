#!/usr/bin/env python3
"""viewengine_sync_test.py [LOOK] -- EMULATOR: the beat ruler and the big waveform
in ONE picture must show the same moment (deck video 2026-12-23: the ruler 20..40 ms
behind). Both are read from the picture: beats from the playhead to the next mark."""
import os, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
import numpy as np                       # noqa: E402
from emu.machine import Machine          # noqa: E402
import repro_freeze as RF, emuinst, viewstyles as VS, hotcue8_markers_test as M     # noqa: E402,E401
look = sys.argv[1] if len(sys.argv) > 1 else "3000"
m = Machine.load("cache/user_icbto_playing.pkl"); mem = m.mem; run = lambda n: m.cpu.run(limit=int(n))   # noqa: E731
RF.install(m, {"core", "pads", "hc"}); s = emuinst.install(mem, look); run(300e6)
R = VS.layout(look); ru = [r for r in R.rec if r["kind"] == "ruler" and r["down"]][0]; wv = [r for r in R.rec if r["kind"] == "waveform"][0]
px = int(wv["box"][0] + (wv["box"][2] - wv["box"][0]) * wv["playhead"]); print("ruler", ru["box"], ru["line"], ru["play"], ru["step"], "wave", wv["box"], px, wv.get("ppx"))
mem.dev.panel_frame = None
vs = {l.split()[2].lstrip("_"): int(l.split()[0], 16) for l in open("build/viewengine/ve.syms") if len(l.split()) == 3}


def phase(row, x, sp):                      # beats from the playhead to the next mark, 0..1; None = no marks
    c = np.flatnonzero(row); c = c[(abs(c - x) > 3)]
    if len(c) < 4: return None
    z = np.exp(2j * np.pi * (c - x) / sp).mean(); return (np.angle(z) / (2 * np.pi)) % 1 if abs(z) > .8 else None


# player 2 plays the same beat in SYNC (its status + beat packets as our deck's own beat):
# the upper row must stand on the lower one
LINK, ME, BEATB, SYS, P2 = 0x0A8D0150, 0x0A8BE5E8, 0x0C0E6D3C, 0x0B704A80, 0x0A8D0150 + 2 * 0x11C
W = lambda a, v, n: [mem.w8(a + i, v >> 8 * i & 255) for i in range(n)]      # noqa: E731
t0, p0 = mem.r32(SYS), mem.r32(0x0C0E6D18); run(float(os.environ.get('LEAD', '1600e6'))); ck = (mem.r32(SYS) - t0) / ((mem.r32(0x0C0E6D18) - p0) / .15)
W(ME, 1, 4)
# BPM x100 whole + the tempo word for the rest (NUDGE= per 100,000: +-200 changes nothing)
want = 12800 / ck * (1 + int(os.environ.get("NUDGE", "0")) / 1e5); bpm = int(want)
W(P2 + 0x90, bpm, 2); W(P2 + 0x92, 0x8000, 2); W(P2 + 0x8C, int(want / bpm * 4096 + .5) << 8, 4); mem.w8(P2 + 0x89, 0x60); print(f"deck clock {ck:.2f} x")
up = [r for r in R.rec if r["kind"] == "ruler" and not r["down"]][0]; two = []


def feed(n):
    for _ in range(int(n / .23e6)):
        b = mem.r8(BEATB); mem.w8(P2 + 0xA6, b); mem.w8(0x0A8BE660 + 2, b); run(.23e6)


feed(float(os.environ.get('SETTLE', '2600e6')))
wsp = 60 / 128 * 150 / wv["ppx"]; far = []; out = []; seen = set()
for k in range(260):
    feed(2.3e6)
    for b in (0, 1):
        a = np.frombuffer(bytes(mem.fb[b]), dtype="<u2").reshape(480, 800)
        v = lambda q: (np.maximum(np.maximum(q >> 11, q >> 6 & 31), q & 31) > 12).all(0)      # noqa: E731    lit columns
        r = v(a[ru["line"] + 3:ru["line"] + 6]); w = v(a[wv["box"][1] + 2:wv["box"][1] + 8]); r[:ru["box"][0] + 1] = r[ru["box"][2] - 3:] = False
        key = (b, r.tobytes(), w.tobytes())
        if key in seen: continue
        seen.add(key); p, q = phase(r, ru["play"], wsp), phase(w, px, wsp)
        u = v(a[up["line"] - 5:up["line"] - 1]); u[:up["box"][0] + 1] = u[up["box"][2] - 3:] = False; u = phase(u, up["play"], wsp)
        if p is not None and u is not None: two.append(((u - p + .5) % 1 - .5) * 60000 / 128)
        # every tick right over its beat line: same columns, the whole ruler long
        cr, cw = (np.flatnonzero(z & ~np.roll(z, 1)) for z in (r, w)); cr = cr[abs(cr - ru["play"]) > 4]; far += [abs(cw - x - (px - ru["play"])).min() for x in cr] if len(cw) > 2 else []          # (else: waveform not in this picture yet)
        if os.environ.get('OUT') and len(cw) and far[-len(cr):] and max(far[-len(cr):]) > 1: print(k, b, 'ticks', cr.tolist(), 'lines', (cw - (px - ru['play'])).tolist()); from PIL import Image; v8 = np.stack([(a >> 11) << 3, (a >> 5 & 63) << 2, (a & 31) << 3], -1).astype('u1'); Image.fromarray(v8).save(f"{os.environ['OUT']}/o{k}_{b}.png")
        if p is not None and q is not None: out.append(((p - q + .5) % 1 - .5) * 60000 / 128)
if not out: print('no marks found', len(seen)); sys.exit('RESULT: FAIL')
if os.environ.get('SHOT'): from PIL import Image; v8 = np.stack([(a >> 11) << 3, (a >> 5 & 63) << 2, (a & 31) << 3], -1).astype('u1'); Image.fromarray(v8).save(os.environ['SHOT'])
o = np.array(out); print(f"{len(o)} pictures: ruler behind the waveform by {np.median(o):+.1f} ms (5 % {np.percentile(o, 5):+.1f}, 95 % {np.percentile(o, 95):+.1f});",
                         "UI to waveform", mem.r32(vs["ve_lag"]) if "ve_lag" in vs else "?", "ms on the deck clock")
far = np.array(far or [99]); print(f"{len(far)} ticks: {(far <= 1).mean() * 100:.1f} % within 1 px of a beat line on the waveform, worst {far.max()} px")
ok = (far <= 1).mean() > .97 and len(o) > 30 and abs(np.median(o)) < 9 and np.percentile(o, 95) - np.percentile(o, 5) < 26      # 1 px of the ruler = 17 ms
t = np.array(two or [999]); print(f"SYNC, {len(t)} pictures: upper row against the lower one {np.median(t):+.1f} ms (5 % {np.percentile(t, 5):+.1f}, 95 % {np.percentile(t, 95):+.1f})")
ok = ok and len(t) > 30 and abs(np.median(t)) < 12 and np.percentile(abs(t), 95) < 26
print("RESULT:", "PASS" if ok else "FAIL"); sys.exit(not ok)
