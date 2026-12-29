#!/usr/bin/env python3
"""touchfx_presets_e2e.py -- EMULATOR, real audio chip: the row under TOUCH FX's pad
(tools/touchfx/ps.c), by touch only. A preset plays while it is held; SAVE puts what
is set now into one; ECHO OUT: the track is cut, the echo rings away, the deck stops
by itself; pressed twice = the track is back."""
import sys
src = open("tools/touchfx_rollbig_e2e.py").read()
exec(src[:src.index("PP.install(mem) if")])                   # noqa: S102  (machine, engine, helpers)
from ghosttap_emu import fb_png                                 # noqa: E402
PP.install(mem) if not FLASHED else None
s = TF.install(mem) if not FLASHED else TF.syms(); v = lambda n: mem.r32(s[n])      # noqa: E731
if not FLASHED: mem.w32(s["tfx_engine"], 2); mem.w16(0x08D36B3A, 0x0009)
for _ in range(3):
    if mem.r32(PP.MODEW) == 7: break
    run(3e6, (705, 37)); run(8e6)
run(8e6, TF.TAB); run(16e6); chk("panel open, the row is there", v("tfx_mode") == 1 and v("ps_head") == 0x31455250)
slot = lambda i: (180 + 81 * i + 38, 275)                       # noqa: E731
SAVE, OUT_, idle = (145, 275), (560, 275), mem.r32(TF.KEYWORD)
rms = lambda a: float(np.sqrt(np.mean(a ** 2))) if len(a) else 0.0     # noqa: E731


def listen(n, xy=None, step=1e7):
    d.asp1.out.clear(); q = []
    for _ in range(int(n)): run(step, xy)
    return np.array(d.asp1.out[::2], dtype="<u4").astype("<i4").astype(float) / 65536


base = rms(listen(12)); fb_png(m, "screenshots/touchfx/presets.png")
PART = sys.argv[1] if len(sys.argv) > 1 else ""                # row | out: the two halves, to run side by side
st = lambda: mem.r8(0x0A8D0150 + 0x89) & 0x40                               # noqa: E731
if PART in ("", "row"):
    for i, eff in enumerate((0, 3, 6, 7)):
        run(1e7, slot(i)); w = mem.r32(TF.KEYWORD)
        chk(f"preset {i + 1}: effect {eff} plays while held ({w:#x})", w >> 29 == 5 and (w >> 26 & 7) == eff and v("ps_play") == i + 1)
        if i == 1: fb_png(m, "screenshots/touchfx/preset_held.png")
        run(1.2e7); chk("   let go: off, still chosen", mem.r32(TF.KEYWORD) == idle and v("tfx_eff") == eff and not v("ps_play"))
    run(8e6, (TF.RX + 30, TF.GB_Y0 + TF.GB_DY + 15)); run(1e7)                 # GATE
    run(8e6, (300, 120)); run(1e7); want = v("tfx_eff"), v("tfx_x"), v("tfx_y")
    run(8e6, SAVE); run(1e7); a = v("ps_save"); fb_png(m, "screenshots/touchfx/presets_save.png"); run(8e6, slot(0)); run(1e7)
    q = v("ps_slot"); chk(f"SAVE, 1: what was set goes in {want} -> {q:#x}", a != 0 and not v("ps_save") and (q & 7, q >> 8 & 255, q >> 16 & 255) == want and want[0] == 2)
    run(8e6, slot(2)); run(1e7); run(1e7, slot(0)); w = mem.r32(TF.KEYWORD); chk(f"   and plays from there ({w:#x})", (w >> 26 & 7) == 2 and v("tfx_x") == want[1]); run(1.2e7)
    run(8e6, SAVE); run(1e7); run(8e6, SAVE); run(1e7); chk("SAVE twice = nothing", not v("ps_save"))
    # pressed twice: the track comes back
    run(8e6, OUT_); lv = []
    for _ in range(400):
        run(2e6)
        if v("ps_out") == 2: break
    chk("ECHO OUT: cut after a beat or two", v("ps_out") == 2 and mem.r32(TF.KEYWORD) >> 26 == 0x2B and not mem.r32(TF.KEYWORD) & 0x3E0)
    fb_png(m, "screenshots/touchfx/echo_out.png")
    run(8e6, OUT_); run(6e7); back = rms(listen(12)); chk(f"pressed again: the track is back ({back:.0f} of {base:.0f}), playing", not v("ps_out") and back > .4 * base and st() and mem.r32(TF.KEYWORD) == idle)
if PART in ("", "out"):
    # the whole way
    p0 = mem.r32(0x0C0E6D20); run(8e6, OUT_)
    while v("ps_out") == 1: run(2e6)
    lv, sts = [], []
    for _ in range(900):
        lv.append(rms(listen(2, step=2e7))); sts.append(v("ps_out"))
        if not v("ps_out"): break
    k = len(lv); print("    level:", [round(x) for x in lv[::max(1, k // 16)]], "end:", [(round(x), y) for x, y in zip(lv[-10:], sts[-10:])])
    end = max(x for x, y in zip(lv, sts) if y > 2)                       # the deck's own stop: a soft tick at most
    lv = [x for x, y in zip(lv, sts) if y == 2]; k = len(lv)
    chk(f"the echo rings and dies: {max(lv[:6]):.0f} -> {max(lv[-6:]):.1f}, the stop itself {end:.0f}", max(lv[:6]) > .15 * base and max(lv[-6:]) < .02 * base and end < .04 * base)
    # (falls steadily: no track in it)
    h = [max(lv[i * k // 6:(i + 1) * k // 6]) for i in range(6)]; chk(f"   steadily, no track in between: {[round(x) for x in h]}", all(b < a for a, b in zip(h, h[1:]) if a > 30))
    run(3e7); p1 = mem.r32(0x0C0E6D20); run(6e7)
    chk(f"then the deck stands still by itself (at {p1} ms, from {p0})", not st() and abs(mem.r32(0x0C0E6D20) - p1) < 30 and v("ps_stops") == 1 and mem.r32(TF.KEYWORD) == idle)
    run(8e6, OUT_); run(1e7); chk("ECHO OUT on a stopped deck does nothing", not v("ps_out")); fb_png(m, "screenshots/touchfx/presets_stopped.png")
    mem.dev.panel_frame = panl.build_frame(keys=["PlayPause"]); c.run(limit=4_000_000); run(1e8); on = rms(listen(14))
    q0 = mem.r32(0x0C0E6D20)
    m2 = Machine.load("cache/emu_fxbig_playing.pkl"); d2 = m2.mem.dev.dspemu; m2.mem.dev.panel_frame = panl.build_frame()    # the same place without any of this
    while m2.mem.r32(0x0C0E6D20) < q0 - 14 * 20: m2.cpu.run(limit=10_000_000)
    d2.asp1.out.clear(); m2.cpu.run(limit=140_000_000); ref = rms(np.array(d2.asp1.out[::2], dtype="<u4").astype("<i4").astype(float) / 65536)
    chk(f"PLAY: the track, at once and as loud as ever ({on:.0f}, there without this: {ref:.0f})", bool(st()) and .6 * ref < on < 1.6 * ref)
chk(f"audio chip fine ({d.error})", d.error is None)
print("RESULT:", "FAIL" if bad else "PASS"); sys.exit(bool(bad))
