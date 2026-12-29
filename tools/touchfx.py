#!/usr/bin/env python3
"""touchfx.py -- TOUCH FX panel on the PERFORM screen (SH side, C module
tools/touchfx/tfx.c, cave build/touchfx/tfx.bin) + its emulator test.

    touchfx.py plan          addresses / sizes
    touchfx.py emu [SNAP]    emulator test (default cache/emu_perform_track.pkl):
                             installs the PERFORM pads + this panel, then taps
                             the TOUCH FX button, drags the X/Y pad, picks
                             effects, DEPTH, FX ON, HOLD, leaves via a pads tab,
                             and checks the SH->DSP word + the screen.

The audio side is the DSP FX engine (tools/fx_dsp/fx.c, installed in place
of real-time key shift -- tools/fx_engine_apply.py). This panel only writes
the tagged word to 0x09D24DD8 (-> DSP mailbox BD8); see tfx.c.
"""
import os
import subprocess
import sys

sys.path[:0] = [".", "tools"]
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "build", "touchfx")
BIN = os.path.join(OUT, "tfx.bin")
SYMS = os.path.join(OUT, "tfx.syms")
TFX_BASE = 0x09844000
BU_BASE, BU_LIMIT = 0x0995E000, 0x09960000        # BUILD UP (tools/touchfx/bu.c)
TFX_LIMIT = 0x09850000
HOOK_BLIT, HOOK_TOUCH = 0x08C92E20, 0x08D5278C
KEYWORD, NOPSITE, MTW = 0x09D24DD8, 0x08D36B3A, 0x0B6C4308
WORD_OFF = 0x00100000                    # untagged: MODS OFF, or the small engine idle
IDLE = 0x80000000 if os.environ.get("TFX_ENGINE", "2") == "2" else WORD_OFF   # big engine: tails ring out
EFFECTS = ("filter", "crush", "gate")
# screen geometry (must match tfx.c)
TAB = (16 + 46, 292 + 7)
# panel geometry = tools/touchfx/tfx.c (2026-12-07 stock-grid layout)
PAD = (116, 70, 616, 248)                # with the preset row (ps.c) under it; 296 without
RX, RW, GB_W, GB_H, GB_DX, GB_DY, GB_Y0 = 642, 140, 68, 30, 72, 34, 88
BTN_Y, BTN_H, BTN_W = 232, 63, 68
DF_X, DF_W, DF_Y0, DF_Y1 = 42, 32, 90, 196          # vertical DEPTH fader


def build():
    if os.environ.get("NOBUILD"):                     # tests side by side
        return
    # The shipping panel now offers PITCH; build it with the same flag as
    # tools/build_studio.sh so a test cannot silently use the old 3-effect
    # panel.
    env = dict(os.environ, FX_PITCH="1")
    subprocess.run(["sh", os.path.join(HERE, "touchfx", "build.sh")], check=True,
                   env=env, stdout=subprocess.DEVNULL)


def syms():
    if not os.path.exists(SYMS):
        build()
    d = {}
    for line in open(SYMS):
        a, _, n = line.split()
        d[n.lstrip("_")] = int(a, 16)
    return d


def blob():
    if not os.path.exists(BIN):
        build()
    return open(BIN, "rb").read()


FX_KEY = os.environ.get("FX_KEY", "1") != "0"   # 1.4 panel/engine default


def word(eff, x, y, depth, on=1, key=0):
    """the tagged SH->DSP word (same layout as tools/fx_dsp/fx.c; FX_KEY:
    depth 5 bits at 9..5, signed key semitones at 4..0)"""
    w = (0x80000000 | (on << 29) | ((eff & 7) << 26) | ((x & 0xFF) << 18) |
         ((y & 0xFF) << 10))
    if FX_KEY:
        return w | (((depth & 0xFF) >> 3) << 5) | (key & 31)
    return w | ((depth & 0xFF) << 2)


def install(mem, engine=True):
    """RAM install for the emulator: code + zeroed bss, chained hooks.
    engine=True also marks the DSP engine as present (the deck installer
    sets tfx_engine only after the DSP FX engine reported success)."""
    s, b = syms(), blob()
    end = s["end"]
    assert TFX_BASE + len(b) <= end <= TFX_LIMIT, hex(end)
    for i, x in enumerate(b):
        mem.w8(TFX_BASE + i, x)
    for a in range(TFX_BASE + len(b), end):
        mem.w8(a, 0)
    bu = os.path.join(OUT, "bu.bin")        # BUILD UP, its own piece of code
    if os.path.exists(bu) and not os.environ.get("NO_BUILDUP"):
        for i, x in enumerate(open(bu, "rb").read()):
            mem.w8(BU_BASE + i, x)
    ps = os.path.join(OUT, "ps.bin")        # SAVE, presets, ECHO OUT: one more piece
    if os.path.exists(ps) and not os.environ.get("NO_PRESETS"):
        for i, x in enumerate(open(ps, "rb").read()):
            mem.w8(s["ps_head"] + i, x)
    import perform_pads as PP
    lit = PP.pbo_lit()                  # behind the pads (draws after them)
    mem.w32(s["tfx_prev_flush"], mem.r32(lit))
    mem.w32(s["tfx_prev_touch"], mem.r32(HOOK_TOUCH))
    if engine:
        mem.w32(s["tfx_engine"], int(os.environ.get("TFX_ENGINE", "2")))
    mem.w32(lit, s["tfx_flush_entry"])
    mem.w32(HOOK_TOUCH, s["tfx_touch_entry"])
    return s


def plan():
    s, b = syms(), blob()
    print(f"code {TFX_BASE:#010x} {len(b)} B, bss to {s['end']:#010x} (limit {TFX_LIMIT:#x})")
    print(f"flush entry {s['tfx_flush_entry']:#010x}  touch entry {s['tfx_touch_entry']:#010x}")


# ----------------------------------------------------------------- emu -----
def emu():
    import numpy as np
    build()   # never test a stale panel (FX_PITCH / FX_KEY flags)
    from emu.machine import Machine
    from emu import panl
    from ghosttap_emu import fb_png
    import perform_pads as PP
    ck = sys.argv[2] if len(sys.argv) > 2 else "cache/emu_perform_track.pkl"
    m = Machine.load(ck)
    mem, c = m.mem, m.cpu
    PP.install(mem, PP.featbits(fxword=FX_KEY))   # 1.4: TOUCH FX owns the word
    if os.environ.get("TFX_HC") == "1":
        # the real install order: 8 hot cues hook the touch pool BEFORE
        # TOUCH FX, so TOUCH FX chains in front of them (1.0.7 fix)
        import hotcue8_test as HT
        hcode, hsyms = HT.build()
        HT.install_hc(mem, hcode, hsyms)
        print(f"  8-hot-cue view installed (touch entry {hsyms['hc_tentry']:#x})")
    s = install(mem)
    mem.w16(NOPSITE, 0x0009)                 # what the engine installer does
    ok = True
    os.makedirs("screenshots/touchfx", exist_ok=True)

    def chk(label, good):
        nonlocal ok
        if not good:
            print(f"CHECK FAIL: {label}")
        ok &= bool(good)

    def run(n, frame=None, keys=()):
        mem.dev.panel_frame = frame or panl.build_frame(keys=list(keys))
        r = c.run(limit=n)
        if "limit" not in str(r):
            print("RUN STOPPED:", r)

    def v(name):
        return mem.r32(s[name])

    def px(buf, x, y):
        return int.from_bytes(buf[(y * 800 + x) * 2:(y * 800 + x) * 2 + 2], "little")

    def log(tag):
        base, n = s["tfx_log"], v("tfx_logn")
        ev = [mem.r32(base + 4 * (i & 31)) for i in range(max(0, n - 12), n)]
        print(f"  log {tag}: " + " ".join(f"{'D' if e >> 31 else 'u'}({(e >> 16) & 0x7FFF},{e & 0xFFFF})" for e in ev))

    def released():
        n = v("tfx_logn")
        return n and not mem.r32(s["tfx_log"] + 4 * ((n - 1) & 31)) >> 31

    def last():
        n = v("tfx_logn")
        return mem.r32(s["tfx_log"] + 4 * ((n - 1) & 31)) if n else 0

    def press(xy, n=8):
        """hold xy until the hook has seen it n times (the emulated UI samples
        touch slowly and with a variable delay)"""
        want = 1 << 31 | (xy[0] & 0x7FFF) << 16 | xy[1]
        seen = 0
        for _ in range(200):
            run(250_000, panl.build_frame(touch=xy))
            if last() == want:
                seen += 1
                if seen >= n:
                    return True
        print("  press never arrived:", xy)
        return False

    def lift():
        for _ in range(200):
            run(250_000)
            if released():
                break
        run(500_000)

    def tap(xy, tag=None, n=4):
        press(xy, n)
        if tag:
            log(tag + " held")
        lift()
        if tag:
            log(tag + " after")

    def state(tag):
        print(f"[{tag}] mode={v('tfx_mode')} eff={v('tfx_eff')} x={v('tfx_x')} "
              f"y={v('tfx_y')} depth={v('tfx_depth')} on={v('tfx_on')} hold={v('tfx_hold')} "
              f"touching={v('tfx_touching')} active={v('tfx_active')} "
              f"word={mem.r32(KEYWORD):#010x} draws={v('tfx_draws')} full={v('tfx_full')} "
              f"pads mode={mem.r8(PP.PST + 2)}", flush=True)

    run(6_000_000)
    # MASTER TEMPO on (the engine is MT-only)
    run(5_000_000, keys=["MasterTempo"])
    run(30_000_000)
    chk("MT on", mem.r8(MTW) == 1)
    chk("PERFORM screen", mem.r32(PP.MODEW) == 7)
    buf = fb_png(m, "screenshots/touchfx/0_perform.png")
    # the TOUCH FX button under the tab stack
    global TAB                       # KEY SHIFT slot when that tab is hidden
    TAB = (16 + 46, 262 + 7) if mem.r8(PP.FEATB) & 1 else (16 + 46, 292 + 7)
    chk("tab drawn", px(buf, 20, TAB[1]) != 0 and v("tfx_draws") > 0)
    state("start")

    # 1. open the panel
    tap(TAB)
    state("open")
    chk("panel open", v("tfx_mode") == 1)
    chk("pads mode HOT CUE", mem.r8(PP.PST + 2) == 0)
    # 2026-11-13: the LIGHT colour check sits in every pixel write now; the
    # first full panel draw lands ~6M steps after the release (was <4M)
    run(10_000_000)
    buf = fb_png(m, "screenshots/touchfx/1_open.png")
    pad_c = px(buf, 200, 200)
    chk("pad drawn", pad_c not in (0,) and v("tfx_full") >= 1)
    chk("word idle", mem.r32(KEYWORD) != word(0, 0, 0, 0) and v("tfx_active") == 0)

    # 2. drag on the pad (FILTER): word follows the finger
    x0, y0, x1, y1 = PAD
    press((150, 240))
    st1 = (v("tfx_x"), v("tfx_y"), mem.r32(KEYWORD))
    state("drag a")
    press((450, 120))
    st2 = (v("tfx_x"), v("tfx_y"), mem.r32(KEYWORD))
    state("drag b")
    d0 = v("tfx_draws")
    # hold until three more presents: with the 8-hot-cue view in the chain
    # (TFX_HC=1, the real install order) the crosshair lands one present
    # later than without it -- measured 2026-11-09: 2 without, 3 with. The
    # control word follows the finger immediately either way.
    for _ in range(40):
        if v("tfx_draws") >= d0 + 3:
            break
        run(1_000_000, panl.build_frame(touch=(450, 120)))
    buf = fb_png(m, "screenshots/touchfx/2_drag_filter.png")
    chk("finger moved x up", st2[0] > st1[0] + 100)
    chk("finger moved y up", st2[1] > st1[1] + 80)
    chk("active while touching", v("tfx_active") == 1 and v("tfx_touching") == 1)
    chk("word = filter", st2[2] == word(0, st2[0], st2[1], v("tfx_depth")))
    # crosshair: a pixel on the vertical line through the finger is the line colour
    cx = x0 + 1 + v("tfx_x") * (x1 - x0 - 3) // 255
    chk("crosshair drawn", px(buf, cx, 200) != px(buf, cx + 6, 200))
    chk("stock strip suppressed", v("tfx_stripped") > 0)
    # 3. release -> off
    lift()
    state("release")
    chk("off after lift", v("tfx_active") == 0 and mem.r32(KEYWORD) == IDLE)

    # 4. pick CRUSH, then GATE; an unimplemented one (ECHO) stays dimmed/inert
    def grid(i):
        return (RX + (i & 1) * GB_DX + GB_W // 2, GB_Y0 + (i >> 1) * GB_DY + GB_H // 2)
    tap(grid(1))
    chk("crush picked", v("tfx_eff") == 1)
    tap(grid(3))
    if IDLE == WORD_OFF:
        chk("ECHO inert (small engine)", v("tfx_eff") == 1)
    else:
        chk("ECHO picked", v("tfx_eff") == 3 and v("tfx_live") == 0xFF)
        b = 12800                                             # this snapshot has no tempo
        for col, beats8 in ((1, 2), (2, 4), (4, 8)):          # 1/4, 1/2, 1 beat
            mem.w16(0x09D24692, b)
            press((PAD[0] + (2 * col + 1) * (PAD[2] - PAD[0]) // 12, 180))
            w = mem.r32(KEYWORD)
            want = 44100 * 60 * 100 / b * beats8 / 8 if b else 0
            chk(f"echo {beats8}/8 beat at {b / 100:.1f} BPM: {((w >> 14) & 0xFFF) * 16} frames, want {want:.0f}",
                w >> 26 == 0x2B and (not b or abs(((w >> 14) & 0xFFF) * 16 - want) <= 16))
        run(4_000_000, panl.build_frame(touch=(PAD[0] + 5 * (PAD[2] - PAD[0]) // 12, 180)))
        fb_png(m, "screenshots/touchfx/2b_echo.png")
        lift()
        mem.w16(0x09D24692, 0xFFFF)                           # as it was
        for i, nm in ((4, "FLANGER"), (7, "REVERB")):
            tap(grid(i)); chk(nm + " picked", v("tfx_eff") == i)
        press((400, 150)); run(4_000_000, panl.build_frame(touch=(400, 150)))
        chk("reverb word", mem.r32(KEYWORD) == word(7, v("tfx_x"), v("tfx_y"), v("tfx_depth")))
        fb_png(m, "screenshots/touchfx/2c_reverb.png")
        lift()
    tap(grid(2))
    chk("gate picked", v("tfx_eff") == 2)
    tap(grid(5))
    chk("PITCH picked", v("tfx_eff") == 5)
    state("pitch")
    tap(grid(2))
    chk("back to gate", v("tfx_eff") == 2)
    state("gate")
    # 5. DEPTH bar to ~half
    tap((DF_X + DF_W // 2, (DF_Y0 + DF_Y1) // 2), tag="depth")
    chk("depth ~half", 115 <= v("tfx_depth") <= 140)
    # 6. HOLD on, touch + lift -> stays active
    tap((RX + GB_DX + BTN_W // 2, BTN_Y + BTN_H // 2), tag="hold")
    chk("hold on", v("tfx_hold") == 1)
    tap((250, 200))
    state("hold")
    chk("held after lift", v("tfx_active") == 1 and
        mem.r32(KEYWORD) == word(2, v("tfx_x"), v("tfx_y"), v("tfx_depth")))
    buf = fb_png(m, "screenshots/touchfx/3_gate_hold.png")
    # 7. FX ON off -> silent word
    tap((RX + BTN_W // 2, BTN_Y + BTN_H // 2))
    chk("fx off", v("tfx_on") == 0 and v("tfx_active") == 0 and mem.r32(KEYWORD) == IDLE)
    tap((RX + BTN_W // 2, BTN_Y + BTN_H // 2), tag="fxon2")
    chk("fx on again (hold)", v("tfx_on") == 1 and v("tfx_active") == 1)
    # 8. MT off -> inert, word off
    run(5_000_000, keys=["MasterTempo"])
    run(30_000_000)
    state("mt off")
    if IDLE == WORD_OFF:
        chk("MT off -> off (small engine)", mem.r8(MTW) != 1 and v("tfx_active") == 0 and mem.r32(KEYWORD) == IDLE)
    else:                                                 # 2026-12-28: the big engine works either way
        chk("MT off -> still on (hold)", mem.r8(MTW) != 1 and v("tfx_active") == 1 and
            mem.r32(KEYWORD) == word(2, v("tfx_x"), v("tfx_y"), v("tfx_depth")))
        # lengths follow the BPM as played: +10 % on the fader = echo 1/1.1
        tap(grid(3)); mem.w16(0x09D24692, 12800)
        x = (PAD[0] + 5 * (PAD[2] - PAD[0]) // 12, 180)
        t0_ = mem.r16(0x0B6C4088)
        press(x); a_ = (mem.r32(KEYWORD) >> 14) & 0xFFF; lift()
        tp = t0_ - 65536 if t0_ > 32767 else t0_
        want = 44100 * 60 * 100 / (12800 * (1 + tp / 10000)) / 2 / 16
        chk(f"echo at tempo {tp / 100:+.2f} %: {a_} x 16 frames, want {want:.0f}", abs(a_ - want) <= 2)
        mem.w16(0x09D24692, 0xFFFF); tap(grid(2))
    buf = fb_png(m, "screenshots/touchfx/4_mt_off.png")
    run(5_000_000, keys=["MasterTempo"])
    run(30_000_000)
    chk("MT on -> back (hold)", v("tfx_active") == 1)
    # 9. a pads tab closes the panel and the pads take it (BEAT JUMP)
    tap((16 + 46, PP.TAB_Y[1] + 7))
    state("beat jump tab")
    chk("panel closed", v("tfx_mode") == 0)
    chk("pads took the tap", mem.r8(PP.PST + 2) == 1)
    chk("word off after close", v("tfx_active") == 0 and mem.r32(KEYWORD) == IDLE)
    buf = fb_png(m, "screenshots/touchfx/5_closed_bj.png")
    tap((16 + 46, PP.TAB_Y[0] + 7))                  # back to HOT CUE
    chk("pads HOT CUE", mem.r8(PP.PST + 2) == 0)
    t0 = v("tfx_touches")
    # 11. reopen + close with the button itself
    tap(TAB)
    chk("reopen", v("tfx_mode") == 1)
    run(4_000_000)
    fb_png(m, "screenshots/touchfx/6_reopen.png")
    tap(TAB)
    chk("close with the button", v("tfx_mode") == 0)
    run(40_000_000)
    buf = fb_png(m, "screenshots/touchfx/8_closed_later.png")
    chk("stock back after close (REV button)", px(buf, 50, 100) != 0)
    # 11b. 1.4 combined engine: the KEY SHIFT tab steps the key, TOUCH FX
    #      writes it into the word (alone, and together with a held effect)
    if FX_KEY:
        import vredirect as VR
        mem.w32(VR.VTBL + 8, 0)                       # no version file
        kl, km, kr = ((b[0] + b[2] // 2, b[1] + b[3] // 2) for b in (PP.KSL, PP.KSM, PP.KSR))
        tap((16 + 46, PP.TAB_Y[2] + 7), tag="ks tab")
        chk("KEY SHIFT tab", mem.r8(PP.PST + 2) == 2)
        tap(kr, tag="key up"); tap(kr, tag="key up2")
        run(6_000_000)
        k = mem.r8(PP.RTKEY)
        chk(f"key +2 ({k})", k == 2)
        chk(f"key-only word {mem.r32(KEYWORD):#x}", mem.r32(KEYWORD) == 0x80000002)
        chk("pads wrote the shadow, not the word",
            mem.r32(PP.KWSHADOW) == PP.KQWORDS[8])
        tap(TAB, tag="open with key")
        run(6_000_000)
        w = word(v("tfx_eff"), v("tfx_x"), v("tfx_y"), v("tfx_depth"), key=2)
        chk(f"effect + key word {mem.r32(KEYWORD):#x} want {w:#x}",
            v("tfx_active") == 1 and mem.r32(KEYWORD) == w)
        tap(TAB, tag="close with key")
        run(6_000_000)
        chk("closed: key stays", mem.r32(KEYWORD) == 0x80000002)
        mem.w32(KEYWORD, 0)                           # a track load clears it
        run(6_000_000)
        chk("key put back after a clear", mem.r32(KEYWORD) == 0x80000002)
        tap((16 + 46, PP.TAB_Y[2] + 7), tag="ks tab2")
        tap(km, tag="key reset")
        run(6_000_000)
        chk("reset -> plain pass-through", mem.r8(PP.RTKEY) == 0 and mem.r32(KEYWORD) == IDLE)
        tap(kl, tag="key down")
        run(6_000_000)
        chk("key -1 word", mem.r32(KEYWORD) == 0x8000001F)
        mem.w8(PP.MSOFF, 1); run(6_000_000)
        chk("MODS OFF -> pass-through", mem.r32(KEYWORD) == WORD_OFF)
        mem.w8(PP.MSOFF, 0); tap(km, tag="key reset2"); run(6_000_000)
        # 11d. fine key (big engine): tab again = step 0.10, again = 0.01
        if IDLE != WORD_OFF:
            KT = (16 + 46, PP.TAB_Y[2] + 7)
            fine = lambda: v("tfx_fine") - (1 << 32 if v("tfx_fine") >> 31 else 0)       # noqa: E731
            sc = lambda n: (run(8_000_000), fb_png(m, f"screenshots/touchfx/9_{n}.png"))  # noqa: E731
            chk("11d: step 1 first", v("tfx_step") == 100)
            sc("key_step1")
            tap(kr); run(4_000_000)
            chk(f"11d: whole step still the pads' ({mem.r8(PP.RTKEY)})", mem.r8(PP.RTKEY) == 1 and fine() == 0)
            tap(KT); chk("11d: step 0.10", v("tfx_step") == 10)
            tap(KT); chk("11d: step 0.01", v("tfx_step") == 1)
            tap(kr); tap(kr); run(4_000_000)
            chk(f"11d: +1.02 ({mem.r8(PP.RTKEY)}, {fine()}), word {mem.r32(KEYWORD):#x}",
                mem.r8(PP.RTKEY) == 1 and fine() == 2 and mem.r32(KEYWORD) == 0xC0000000 | 102)
            sc("key_102")
            c0 = fine(); press(kr, 4)
            for _ in range(12):
                run(4_000_000, panl.build_frame(touch=kr))
            lift(); run(2_000_000)
            chk(f"11d: held = repeats ({c0} -> {fine()})", fine() > c0 + 3)
            tap(TAB); run(6_000_000)                  # with an effect held: semitones in the word, cents sent before
            ce = mem.r8(PP.RTKEY) * 100 + fine(); w = mem.r32(KEYWORD)
            chk(f"11d: effect word {w:#x} carries the nearest semitone of {ce}", w >> 29 == 5 and w & 31 == mem.r8(PP.RTKEY))
            tap(TAB); tap(KT); tap(KT); chk("11d: round to step 1 or on", v("tfx_step") in (1, 10, 100))
            while v("tfx_step") != 10:
                tap(KT)
            for _ in range(3):
                tap(kl)
            run(4_000_000)
            chk(f"11d: 0.10 down x3 from {ce}: {(mem.r8(PP.RTKEY) ^ 128) - 128} {fine()}", ((mem.r8(PP.RTKEY) ^ 128) - 128) * 100 + fine() == ce - 30)
            tap(km); run(4_000_000)
            chk("11d: middle = reset", mem.r8(PP.RTKEY) == 0 and fine() == 0 and mem.r32(KEYWORD) == IDLE)
            tap(kr); run(4_000_000)
            chk("11d: +0.10", mem.r32(KEYWORD) == 0xC0000000 | 10)
            sc("key_010")
            run(5_000_000, keys=["MasterTempo"]); run(30_000_000)
            chk("11d: MT off clears the cents", mem.r8(MTW) != 1 and fine() == 0 and mem.r32(KEYWORD) == IDLE)
            run(5_000_000, keys=["MasterTempo"]); run(30_000_000)
            tap(KT); tap(KT); chk("11d: back to step 1", v("tfx_step") == 100)
        # 11c. MT off + a tap on [>]: MT switches itself on, the key stays 0
        #      (pads ignore keys with MT off: 2026-10-21 freeze); the next
        #      tap steps the key; MT off by hand afterwards is left alone
        run(5_000_000, keys=["MasterTempo"]); run(30_000_000)
        chk("11c: MT off", mem.r8(MTW) != 1)
        n0 = v("tfx_mtkey")
        tap(kr, tag="key up mt")
        run(30_000_000)
        chk(f"11c: tap turned MT on, key still 0 (mtkey +{v('tfx_mtkey') - n0}, key {mem.r8(PP.RTKEY)})",
            mem.r8(MTW) == 1 and v("tfx_mtkey") == n0 + 1 and mem.r8(PP.RTKEY) == 0)
        tap(kr, tag="key up after mt")
        run(6_000_000)
        chk(f"11c: next tap steps the key ({mem.r8(PP.RTKEY)})", mem.r8(PP.RTKEY) == 1)
        run(5_000_000, keys=["MasterTempo"]); run(30_000_000)
        chk("11c: MT off by hand stays off (key reset by the pads)",
            mem.r8(MTW) != 1 and v("tfx_mtkey") == n0 + 1 and mem.r8(PP.RTKEY) == 0)
        run(5_000_000, keys=["MasterTempo"]); run(30_000_000)
        chk("11c: MT back on", mem.r8(MTW) == 1)
        tap((16 + 46, PP.TAB_Y[0] + 7))               # back to HOT CUE
    # 12. FEATB bit 4 (TOUCH FX hidden): the button is no longer drawn
    mem.w8(PP.FEATB, mem.r8(PP.FEATB) | 4)
    d0 = v("tfx_draws")
    run(20_000_000)
    chk("hidden: not drawn", v("tfx_draws") == d0)
    # 13. hidden + MODS OFF: a tap on the spot goes to the firmware (in the
    #     emulator a stock hot-cue-row press then stalls the panel link --
    #     known emulator gap, CLAUDE.md sec. 48 -- so this stays last)
    mem.w8(PP.MSOFF, 1)
    press(TAB, 2)
    chk("MODS OFF + hidden: no open", v("tfx_mode") == 0)
    mem.w8(PP.MSOFF, 0)
    mem.w8(PP.FEATB, mem.r8(PP.FEATB) & ~4 & 0xFF)
    print(f"touches seen {v('tfx_touches') - t0}, full redraws {v('tfx_full')}, flushes drawn {v('tfx_draws')}")
    print("RESULT:", "PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "plan"
    if cmd == "plan":
        plan()
    elif cmd == "emu":
        sys.exit(0 if emu() else 1)
