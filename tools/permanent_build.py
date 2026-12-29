#!/usr/bin/env python3
"""permanent_build.py STOCK.UPD OUT.UPD [--mode rgb] [--banner 1.16]
             [--no-pads] [--no-versions] [--extras all|centre,keyshift,...]
EXPERIMENTAL: bake the mods into an update file ("permanent mode").

!!! Flashed on the user's own decks (2026-12-07: both the modded update
!!! and the stick-loader update worked). Flashing firmware is still the one
!!! thing in this project that can leave a deck needing a service centre. Early tests
!!! (Sept 2026) that changed the main firmware showed "MAIN CPU ERROR" and
!!! were recovered by re-flashing the official file; the cause (a block
!!! checksum the old packer did not update) has been fixed since, and every
!!! file this tool writes is checked and BOOTED in the emulator through the
!!! deck's own startup code before it is kept.

What it does, from the user's own official XDJ-700 v1.15 update file:
  * decodes the main firmware block and applies, at the same addresses the
    RAM installers use: overview waveform (mode), key/stem version
    switching, the UTILITY settings rows and the PERFORM pads -- by running each
    mod's own emulator installer against the firmware image instead of
    live memory;
  * --extras: mods whose code lives in RAM OUTSIDE the firmware image
    (centre colours 0x098A0000, phase meter 0x09798000, 8 hot cues
    0x09790000, live stems 0x09836000, live key shift = a patched copy of
    the DSP program at 0x097A0000). Their bytes ride on the END of the
    decoded image (compressed with it) and a 52-byte boot copier, called
    from startup's empty init hook (pool 0x080009E0 -> 0x08CB8714 = rts)
    with the caches off and before the DSP boots, zero-fills each RAM home
    and copies the bytes in. The pool words that arm them (display flush
    chain hc -> pm -> pads, audio read hook, centre painter, DSP program
    source/length, BD8 store NOP) are baked into the image, exactly the
    end state the USB installers leave. Key shift needs no hot patch: the
    deck's own cold DSP boot loads the patched program copy.
    NOT bakeable: theme switching (tables >= 42 KB compressed even for one
    theme) and FLAC/Opus (~120 KB): the flash slot has ~27 KB free after
    the in-image mods, ~16.6 KB after all five extras;
  * version record -> BANNER (UTILITY shows it) and the update banner ->
    BANNER, so the deck's updater accepts it (it needs a different
    version from the installed one);
  * re-compresses with our encoder (37.8 KB tighter than Pioneer's on
    stock, which is the room the code needs), refuses if it does not fit,
    recomputes the block checksums, round-trips the file, and leaves the
    boot stub, block 0 and the PANL section byte-identical to stock.

To go back to stock: --stock builds the same firmware with ONLY the version
number changed, numbered above whatever the deck reports. Pioneer's own 1.15
file can be refused as older once a modded build has been flashed, so this is
the reliable way back ("nothing ticked" in the app is NOT this: it still bakes
the UTILITY rows and the boot copier).

Writing a file needs --i-know-flashing-can-brick (and read this header
first). The --emu boot-test now also taps through the baked PERFORM
screen and checks every boot-copied byte + hook chain (with XDJ_DSP_EMU=1
also that the real DSP booted the key-shift program); SAVE=x.pkl keeps the
booted snapshot for tools/permanent_extras_emu.py (feature test).
What --emu can NOT prove: a real flash (power loss mid-write, a worn
flash chip) -- that part is inherently deck-side. Never flash
without the official recovery file on hand and a full battery/UPS.

   permanent_build.py STOCK OUT --i-know-flashing-can-brick
   then  permanent_build.py --emu OUT
"""
import argparse
import hashlib
import os
import re
import struct
import sys

sys.path[:0] = [".", "tools", "mods"]
import fwtool                       # noqa: E402
import lzss_boot as L               # noqa: E402

BASE = 0x08000000
OFFICIAL = "73edec9802da51672257c2599efc04209dc92478fcbaa1a0425b3b122e33f99c"
VERSION_AT = 0x740                  # "1.15" in the version record (decoded block 1)


class ImgMem:
    """r8/w8/r16/w16/r32/w32 over the decoded firmware image (SH address
    space at 0x08000000); anything outside the image is refused."""
    def __init__(self, buf):
        self.b = buf

    def _o(self, a, n):
        o = a - BASE
        if not (0 <= o and o + n <= len(self.b)):
            raise ValueError(f"{a:#x} is outside the firmware image")
        return o

    def r8(self, a):
        return self.b[self._o(a, 1)]

    def w8(self, a, v):
        self.b[self._o(a, 1)] = v & 0xFF

    def r16(self, a):
        return struct.unpack_from("<H", self.b, self._o(a, 2))[0]

    def w16(self, a, v):
        struct.pack_into("<H", self.b, self._o(a, 2), v & 0xFFFF)

    def r32(self, a):
        return struct.unpack_from("<I", self.b, self._o(a, 4))[0]

    def w32(self, a, v):
        struct.pack_into("<I", self.b, self._o(a, 4), v & 0xFFFFFFFF)


class SplitMem(ImgMem):
    """ImgMem plus the RAM homes of the USB-only modules. Writes inside a
    declared region (`region()`) are collected instead of refused; the
    boot copier (boot_tail) fills every region at startup (zeros, or the
    firmware bytes it copies) and then copies the collected bytes there.
    Reads of a region return what the deck will hold after the copier ran."""
    def __init__(self, buf):
        super().__init__(buf)
        self.ram = {}
        self.regions = []            # (start, end, copy_src or None, name)

    def region(self, start, end, name, src=None):
        assert start % 4 == 0 and end % 4 == 0 and end > start
        assert start >= BASE + len(self.b) or end <= BASE
        for s, e, _, n in self.regions:
            if start < e and s < end:
                raise ValueError(f"{name} {start:#x}..{end:#x} overlaps {n}")
        self.regions.append((start, end, src, name))

    def _reg(self, a):
        for s, e, src, _ in self.regions:
            if s <= a < e:
                return s, src
        return None

    def baseline(self, a):
        s, src = self._reg(a)
        return 0 if src is None else self.b[src + (a - s) - BASE]

    def r8(self, a):
        if self._reg(a) is None:
            return super().r8(a)
        return self.ram.get(a, self.baseline(a))

    def w8(self, a, v):
        if self._reg(a) is None:
            return super().w8(a, v)
        self.ram[a] = v & 0xFF

    def r16(self, a):
        return self.r8(a) | self.r8(a + 1) << 8

    def w16(self, a, v):
        self.w8(a, v)
        self.w8(a + 1, v >> 8)

    def r32(self, a):
        return self.r16(a) | self.r16(a + 2) << 16

    def w32(self, a, v):
        self.w16(a, v)
        self.w16(a + 2, v >> 16)

    def write(self, a, data):
        for i, x in enumerate(data):
            self.w8(a + i, x)


# ---- mods that live OUTSIDE block1 (copied to their RAM homes at boot) ----
# The USB installers survey + write these areas and then arm one pool word;
# here the pool words are baked into the image and boot_tail() makes the
# areas hold exactly what the installers leave there. Themes (tables.bin:
# >= 42 KB compressed even for ONE theme) and FLAC/Opus (vfile.bin: ~120 KB
# compressed) are each bigger than all the room left in the flash slot
# (~27 KB after the in-image mods): those stay USB-only.
EXTRAS = ("centre", "phasemeter", "hotcue8", "stems", "keyshift", "touchfx",
          "utility", "trackfilter", "titlekey", "bjqueue", "listinfo", "doubles", "assist", "setrec", "themes", "fxbig")
# bjqueue goes in with the pads by itself (build()); keyshift and touchfx share the DSP hook + home: one or the other
DSP_EXCLUSIVE = ("keyshift", "touchfx")
FLUSH_POOL = 0x08C92E20                 # display flush (pads / pm / hc chain)
ENTRY_POOL, ENTRY_STUB = 0x080009E0, 0x08CB8714   # startup's empty init hook
TAIL_ALIGN = 32


def _path(rel):
    try:
        from emu.paths import repo_root
        root = repo_root()
    except Exception:
        root = None
    p = os.path.join(root, rel) if root else rel
    if not os.path.exists(p):
        import shbuild                  # public checkout: build/ is
        t = shbuild.twin(rel)           # gitignored, prebuilt/deck isn't
        if t:
            tp = os.path.join(root, t) if root else t
            if os.path.exists(tp):
                p = tp
    return p


def _syms(rel):
    s = {}
    for line in open(_path(rel)):
        a_, _, n_ = line.split()
        s[n_.lstrip("_")] = int(a_, 16)
    return s


def _blob(rel):
    return open(_path(rel), "rb").read()


def bake_centre(mem, log):
    import rgb_detail as RD
    _, syms = RD.cw_build()
    mem.region(RD.CW_BASE, (syms["end"] + 3) & ~3, "centre colours")
    mem.region(RD.SLOT7, RD.SLOT7 + 4, "centre PWV7 slot header")
    RD.install(mem)
    log(f"centre waveform colours (module copied to {RD.CW_BASE:#x} at boot)")


def bake_phasemeter(mem, log):
    import perform_pads as PP
    s = _syms("build/phasemeter/pm.syms")
    img = _blob("build/phasemeter/pm.bin")
    base = s["pm_entry"]
    end = (max(s["pm_mode"] + 4, s["pm_n"] + 4, s["pm_layer"] + 4, s.get("end", 0)) + 3) & ~3
    for k, v in s.items():   # every byte we own must be inside the cave
        assert v < end or (k == "end" and v == end), \
            f"phase-meter symbol {k} at {v:#x} is past {end:#x}"
    mem.region(base, end, "phase meter")
    live = mem.r32(FLUSH_POOL)
    assert live in (PP.ORIG_BLIT, PP.hooks()[1][2]), hex(live)
    mem.write(base, img)
    mem.w32(s["pm_prev"], live)
    mem.w32(s["pm_mode"], 1)
    mem.w32(FLUSH_POOL, base)
    log(f"phase meter ({base:#x}, chains {live:#x})")


def bake_hotcue8(mem, log):
    import perform_pads as PP
    s = _syms("build/hotcue8/hc.syms")
    img = _blob("build/hotcue8/hc.bin")
    base = s["hc_table"]
    assert base == PP.HC_BASE, "hc.bin built for another HC_BASE"
    if mem.r32(PP.PC0) == 0:
        raise SystemExit("REFUSED: 8 hot cues need the PERFORM pads")
    mem.region(base, (s.get("end", s["hc_count"] + 4) + 3) & ~3, "8 hot cues")
    live = mem.r32(FLUSH_POOL)
    live_t = mem.r32(PP.HOOK_TOUCH)
    mem.write(base, img)
    mem.w32(s["hc_prev"], live)
    mem.w32(s["hc_tprev"], live_t)
    mem.w32(s["hc_armed"], 1)
    mem.w32(FLUSH_POOL, s["hc_entry"])
    mem.w32(PP.HOOK_TOUCH, s["hc_tentry"])
    # swipe between the pages + REC on D-H (tools/hcpad; until 2.3 only the cable
    # and stick installs had it)
    h = _syms("build/hcpad/hp.syms")
    mem.region(h["hp_touch_entry"], (h["end"] + 3) & ~3, "hot cue swipe + REC")
    mem.write(h["hp_touch_entry"], _blob("build/hcpad/hp.bin"))
    mem.w32(h["hp_prev_touch"], s["hc_tentry"])
    mem.w32(PP.HOOK_TOUCH, h["hp_touch_entry"])
    log(f"8 hot cues ({base:#x}, flush chains {live:#x}, touch chains {live_t:#x})")


STEMS_DIRECT = 0x08DDFFD4               # media API direct read slot (stems_apply)
STEMS_POLL, STEMS_POLL_ACC = 0x08C1D56C, 0x08BF2BCC   # fast mute trigger (stems_apply)


def bake_stems(mem, log):
    import perform_pads as PP
    import vredirect as VR
    s = _syms("build/stems/sm.syms")
    img = _blob("build/stems/sm.bin")
    base, end, entry = s["sm_table"], (s["end"] + 3) & ~3, s["sm_fread"]
    if mem.r32(PP.PC0) == 0:
        raise SystemExit("REFUSED: live stems need the PERFORM pads")
    mem.region(base, end, "live stems")
    live = mem.r32(VR.HOOK)
    assert live in (VR.FREAD, VR.VCAVE), hex(live)
    mem.write(base, img)
    mem.w32(s["sm_prev"], live)
    mem.w32(VR.HOOK, entry)
    if mem.r32(STEMS_DIRECT) == VR.FREAD:
        mem.w32(STEMS_DIRECT, entry)
    # fast mute trigger: the player task's buffer-level poll (stems_apply)
    if "sm_poll_entry" in s and mem.r32(STEMS_POLL) == STEMS_POLL_ACC:
        mem.w32(STEMS_POLL, s["sm_poll_entry"])
    log(f"live stems ({base:#x}, chains {live:#x})")


# Key shift: the DSP program boots from SH RAM through two pools (sole users
# in the DSP boot module 0x08C37xxx, CLAUDE.md §95). The boot copier makes a
# copy at KS_COPY (before startup boots the DSP); the copy gets ks.bin
# appended at DSP 0xC005F4C0 (+ its zeroed state), the block-puller call
# re-pointed and the two stretcher staging loads re-pointed at KS.pbuf (the
# v2 patch, hardware-proven over USB by ksh.c). The firmware's own cold DSP
# boot then loads the patched copy: no hot patch, no DSP reset. The
# original program in the image stays stock.
KS_POOL_LEN, KS_POOL_SRC = 0x08D78AC8, 0x08C37918
KS_IMG, KS_IMG_LEN = 0x0800E770, 0x0005F4C0
KS_COPY = 0x097A0000                    # the reload route's surveyed area
KS_CALL_OFF, KS_CALL_OLD = 0x8D64, 0x0027D290
KS_PADDR = (0xC001CD40, 0xC001CD98, 0xC001CE34, 0xC001CE48)
KS_POLD = (0x3356B828, 0x0308C168, 0x01D6B828, 0x0188C168)
KS_NOP_SITE = 0x08D36B3A                # tempo-copy store -> mailbox BD8
KS_STATE = 0x260                        # zeroed after the code (as ksh.c)
# TOUCH FX engine: its state struct is smaller and the live installer zeroes
# 0x180 (tools/fx_dsp/build_fxh.sh -DZSTATE=0x180). With 0x260 the 1.4
# combined engine (2,480 B) ran 0xD0 past 0xC0060000 and every Touch FX
# flash build failed (2026-12-06).
FX_STATE = 0x180


def ks_parts(engine="keyshift"):
    """(DSP code, its pbuf address) for the key-shift or TOUCH FX engine,
    checked against the hardware-proven ksh installer that carries it"""
    d, code, pb = (("build/keyshift", "ks", "KS") if engine == "keyshift"
                   else ("build/fx", "fx", "FX"))
    ks = _blob(f"{d}/{code}.bin")
    pbuf = _syms(f"{d}/{code}.syms")[pb]
    hs = _syms(f"{d}/ksh.syms")
    hb = _blob(f"{d}/ksh.bin")
    o = hs["ks_dsp"] - hs["ksh_entry"]
    assert hb[o:o + len(ks)] == ks, "ks.bin differs from the hardware-proven ksh build"
    return ks, pbuf


def ks_newcall():
    disp = ((KS_IMG_LEN - (KS_CALL_OFF & ~31)) >> 2) & 0x1FFFFF
    return (KS_CALL_OLD & ~(0x1FFFFF << 7)) | disp << 7


def bake_keyshift(mem, log, engine="keyshift"):
    ks, pbuf = ks_parts(engine)
    new_len = KS_IMG_LEN + ((len(ks) + 7) & ~7) + (
        KS_STATE if engine == "keyshift" else FX_STATE)
    assert new_len <= 0x60000                     # 0xC0060000 = runtime cos table
    assert mem.r32(KS_POOL_LEN) == KS_IMG_LEN
    assert mem.r32(KS_POOL_SRC) == KS_IMG | 0xA0000000
    assert mem.r32(KS_IMG + KS_CALL_OFF) == KS_CALL_OLD
    assert mem.r16(KS_NOP_SITE) == 0x1C15
    mem.region(KS_COPY, KS_COPY + KS_IMG_LEN, "key shift: DSP program copy", src=KS_IMG)
    mem.region(KS_COPY + KS_IMG_LEN, KS_COPY + new_len, "key shift: DSP code + state")
    mem.write(KS_COPY + KS_IMG_LEN, ks)
    mem.w32(KS_COPY + KS_CALL_OFF, ks_newcall())
    for i, (a, old) in enumerate(zip(KS_PADDR, KS_POLD)):
        assert mem.r32(KS_COPY + a - 0xC0000000) == old, hex(a)
        c = (pbuf >> 16) if i & 1 else (pbuf & 0xFFFF)
        mem.w32(KS_COPY + a - 0xC0000000, (old & ~(0xFFFF << 7)) | c << 7)
    mem.w32(KS_POOL_SRC, KS_COPY | 0xA0000000)
    mem.w32(KS_POOL_LEN, new_len)
    mem.w16(KS_NOP_SITE, 0x0009)
    log(f"{'live key shift' if engine == 'keyshift' else 'TOUCH FX engine'} "
        f"(DSP program copy at {KS_COPY:#x}, {new_len:#x} B, "
        f"loaded by the deck's own DSP boot)")


TFX_TOUCH = 0x08D5278C                  # touch hook pool (pads chain it too)


def bake_touchfx(mem, log):
    """TOUCH FX: the DSP effects engine (same slot as key shift) + the
    full-area PERFORM panel (tools/touchfx), chained in front of the
    flush and touch hooks like touchfx_apply.py does over USB."""
    import perform_pads as PP
    if mem.r32(PP.PC0) == 0:
        raise SystemExit("REFUSED: TOUCH FX needs the PERFORM pads")
    if not getattr(mem, "fxbig", False):
        bake_keyshift(mem, log, engine="touchfx")
    s = _syms("build/touchfx/tfx.syms")
    img = _blob("build/touchfx/tfx.bin")
    base = s["tfx_flush_entry"]
    mem.region(base, (s["end"] + 3) & ~3, "TOUCH FX panel")
    mem.write(base, img)
    lit = PP.pbo_lit()                 # behind the pads: draws after them
    lf, lt = mem.r32(lit), mem.r32(TFX_TOUCH)
    assert lf == PP.ORIG_BLIT, hex(lf)
    mem.w32(s["tfx_prev_flush"], lf)
    mem.w32(s["tfx_prev_touch"], lt)
    if getattr(mem, "fxbig", False):      # the engine comes later; BUILD UP needs it
        for part, name in (("bu", "BUILD UP"), ("ps", "effect presets + ECHO OUT")):
            if part == "ps" and getattr(mem, "no_presets", False):
                continue
            bu = _blob(f"build/touchfx/{part}.bin")
            mem.region(s[part + "_head"], (s[part + "_head"] + len(bu) + 3) & ~3, name)
            mem.write(s[part + "_head"], bu)
    else:
        mem.w32(s["tfx_engine"], 1)
    mem.w32(TFX_TOUCH, s["tfx_touch_entry"])
    mem.w32(lit, base)
    log(f"TOUCH FX panel ({base:#x}, chains {lf:#x} / {lt:#x})")


def bake_fxbig(mem, log):
    """the big effects engine (ECHO FLANGER REVERB, ROLL over the track, BUILD UP).
    It lives in the audio chip's top memory, which the chip's own boot loader
    cannot reach: the cable install's one-shot is carried along and runs by itself
    25 s after power-on (tools/keyshift_dsp/ksh.c KSHBOOT). LAST: it must be first
    on the display hook, and takes itself off again."""
    s, t = _syms("build/fxe/kshb.syms"), _syms("build/touchfx/tfx.syms")
    img, base = _blob("build/fxe/kshb.bin"), s["ksh_entry"]
    assert mem.r16(KS_NOP_SITE) == 0x1C15
    mem.region(base, (base + len(img) + 3) & ~3, "big effects engine")
    mem.write(base, img)
    mem.w32(s["ksh_prev"], mem.r32(FLUSH_POOL))
    mem.w32(s["ksh_eng"], t["tfx_engine"])
    mem.w32(s["ksh_flag"], 0x4B534831)
    mem.w32(FLUSH_POOL, base)
    mem.w16(KS_NOP_SITE, 0x0009)
    log(f"big effects engine ({base:#x}: goes in by itself 25 s after power-on)")


def bake_trackfilter(mem, log):
    """SMART, MY SET and the track filter (= install step 5t)"""
    import trackfilter as TF
    s = _syms("build/trackfilter/tf.syms")
    mem.region(s["tf_head"], (s["end"] + 3) & ~3, "SMART / MY SET / track filter")
    mem.region(0x09966000, 0x0996B5F0, "MY SET's rows (zero)")
    TF.install(mem)
    log(f"SMART, MY SET and the track filter ({s['tf_head']:#x})")


def bake_titlekey(mem, log):
    """the shifted key in the title bar, MASTER TEMPO twice = KEY SHIFT (= step 5y)"""
    s = _syms("build/titlekey/tk.syms")
    mem.region(s["tk_entry"], (s["end"] + 3) & ~3, "title-bar key")
    mem.write(s["tk_entry"], _blob("build/titlekey/tk.bin"))
    for pool, prev, ent in ((FLUSH_POOL, "tk_prev", "tk_entry"), (TFX_TOUCH, "tk_prev_touch", "tk_touch_entry")):
        mem.w32(s[prev], mem.r32(pool))
        mem.w32(pool, s[ent])
    log(f"title-bar key ({s['tk_entry']:#x})")


# The firmware has every message in 18 languages (352 each: pointer tables from
# 0x091B7488, their starts at 0x08E608A0). English only = all 18 starts point at the
# English table and the other texts are blank: 77 KB more room in the flash slot.
LANG_PTR, LANG_N, LANG_EACH, LANG_END = 0x08E608A0, 18, 352, 0x091BD784


def trim_languages(mem, log):
    t = [mem.r32(LANG_PTR + 4 * i) for i in range(LANG_N)]
    assert t[0] == 0x091B7488 and all(b - a == 4 * LANG_EACH for a, b in zip(t, t[1:])), "language tables moved"
    eng = {mem.r32(t[0] + 4 * k) for k in range(LANG_EACH)}
    rest = {mem.r32(a) for a in range(t[1], LANG_END, 4)} - {0} - eng
    lo, hi = min(rest), max(rest)
    while mem.r16(hi):
        hi += 2
    assert max(eng) < lo and hi < t[0], "English texts are not on their own"
    for i in range(1, LANG_N):
        mem.w32(LANG_PTR + 4 * i, t[0])
    for a, b in ((lo, hi), (t[1], LANG_END)):
        mem.b[a - BASE:b - BASE] = bytes(b - a)
    log(f"messages in English only ({(hi - lo + LANG_END - t[1]) // 1024} KB of other languages left out)")


def bake_themes(mem, log, names=None, start=None):
    """On-deck theme switching (tools/theme_switch.py): code + tables at
    their RAM home (UTILITY > THEME). `start` = a theme name: its colours
    are pre-applied to the image's artwork and the switcher is told so, so
    the deck boots in that theme and THEME > OFF restores stock exactly.
    A flashed update takes a few colour themes (flash_themes), not all."""
    import numpy as np
    import theme_switch as TS
    import mysettings as MS
    names = list(names or TS.default_names())
    code, _ = TS.build_code()
    w = np.frombuffer(bytes(mem.b[:len(mem.b) // 2 * 2]), "<u2")
    data = bytearray(TS.blob(names, w))
    end = (TS.TS_DATA + len(data) + 3) & ~3
    assert TS.TS_BASE + len(code) <= TS.TS_DATA and end <= TS.TS_END
    mem.region(TS.TS_BASE, end, "theme switching")
    if start in names:
        t = names.index(start) + 1
        regs, S, Ds, _ = TS.tables(names, w)
        new = TS.model_switch(w, regs, S, Ds[t - 1])
        diff = np.nonzero(new != w)[0]
        for i in diff:
            mem.w16(BASE + 2 * int(i), int(new[i]))
        data[32] = data[33] = t                      # header cur / target
        log(f"theme {start} pre-applied ({len(diff)} px)")
    mem.write(TS.TS_DATA, bytes(data))
    mem.write(TS.TS_BASE, code)
    nm = (start.upper().encode()[:15] if start in names else b"OFF")
    for i, b in enumerate(nm.ljust(16, b"\0")):
        mem.w8(MS.MSTNAME + i, b)
    log(f"theme switching ({len(names)} themes, {TS.TS_BASE:#x})")


def flash_themes():
    """three colour themes fit beside a normal set of mods (22 KB + 4 KB each more);
    LIGHT needs an add-on and 60 KB more: cable and stick only"""
    import theme_switch as TS
    first = os.environ.get("XDJ_THEME_FIRST") or ""
    n = [x for x in TS.default_names() if x != "light"]
    return ([first] if first in n else []) + [x for x in n if x != first][:3 - (first in n)]


# UTILITY rows (tools/utility, CLAUDE.md sec. 127): the stock UTILITY table
# is .data -- image 0x08E634B4 (16 x 52 B), copied by startup to RAM
# 0x0E736410, count word image 0x08E637F4 -> RAM 0x0E736750. The module
# (boot-copied to its RAM home) carries a copy of the 16 image records +
# our 5; the four table pools (code) point at it and the image's count
# word says 21, so the .data copy brings the right count up with the deck.
UT_IMG_TAB, UT_IMG_COUNT = 0x08E634B4, 0x08E637F4


def bake_utility(mem, log):
    import utility as U
    assert U.STOCK_TAB - UT_IMG_TAB == U.COUNT - UT_IMG_COUNT == 0x058D2F5C
    stock = bytes(mem.r8(UT_IMG_TAB + i) for i in range(U.STOCK_N * U.REC))
    assert struct.unpack_from("<I", stock)[0] == 0xA80D486C, "UTILITY table moved"
    assert mem.r32(UT_IMG_COUNT) == U.STOCK_N
    base, img, s = U.image(stock)
    mem.region(base, (s["end"] + 3) & ~3, "UTILITY rows")
    mem.write(base, img)
    for p in U.POOLS:
        assert mem.r32(p) == U.STOCK_TAB, hex(p)
        mem.w32(p, s["ut_tab"])
    mem.w32(UT_IMG_COUNT, U.STOCK_N + U.NOURS)
    if "ut_tick" in s:                      # the settings at start-up (UT_LINK=1 builds)
        assert mem.r32(U.TICK) == U.TICK_STOCK
        mem.w32(U.TICK, s["ut_tick"])
    if os.environ.get("XDJ_UPD_START"):      # starting settings: taken once at every power-on
        mem.w32(s["ut_start"], int(os.environ["XDJ_UPD_START"]))
        log("starting settings: " + os.environ["XDJ_UPD_START"])
    log(f"UTILITY rows ({base:#x}; table pools + count 16 -> {U.STOCK_N + U.NOURS} in the image)")


# USB-stick loader (tools/usbloader, docs/USBLOADER.md): the ONLY change a
# loader-only update makes. At every stick mount the deck's own
# MYSETTING.DAT reader opens files through pool 0x08DE39A4 (users only
# 0x08DE38BA / 0x08DE3904); ld_open reads XDJMODS/PACK.BIN first (a
# recorded cable install, tools/stick_pack.py) and replays it, then opens
# what the deck asked for. No pack on the stick = a stock deck.
LD_POOL, LD_STOCK_OPEN = 0x08DE39A4, 0x08DDF53C
# second trigger (2026-12-02, docs/LINK_STICK_LOADER.md): the mount-table
# state setter the main task calls when the OTHER player's stick has been
# mounted over LINK and its library read -> the loader reads the pack from
# that stick. Header +12 = ld_link (0 in loaders built before).
LD_LINK_POOL, LD_STOCK_SETTER = 0x08D7A24C, 0x08CF4876


def bake_artguard(mem, log):
    """every modded image: the picture decoder must stay out of our modules"""
    import artguard
    artguard.install(mem)
    log("album covers bigger than 80x80 are refused (they unpacked over the mods)")


def bake_stickloader(mem, log):
    bake_artguard(mem, log)
    # dev tree: never flash a loader older than its source (the app bundle
    # ships a fresh build and no source, so this check is skipped there)
    here = os.path.dirname(os.path.abspath(__file__))
    srcs = [os.path.join(here, "usbloader", n) for n in ("lc.c", "ldentry.S")]
    bin_ = _path("build/usbloader/ld.bin")
    if all(os.path.exists(p) for p in srcs + [bin_]):
        assert max(map(os.path.getmtime, srcs)) <= os.path.getmtime(bin_), \
            "build/usbloader/ld.bin is older than its source: run tools/usbloader/build.sh"
    s = _syms("build/usbloader/ld.syms")
    img = _blob("build/usbloader/ld.bin")
    base = s["ld_head"]
    assert base == 0x09890000, "ld.bin built for another LD_BASE"
    assert img[:4] == b"LDR2", "not the stick loader"
    assert mem.r32(LD_POOL) == LD_STOCK_OPEN, "open pool not stock"
    link = struct.unpack_from("<I", img, 12)[0]
    assert link == s.get("ld_link", 0), "ld.bin header +12 disagrees with ld.syms"
    if link:
        assert mem.r32(LD_LINK_POOL) == LD_STOCK_SETTER, "LINK setter pool not stock"
    mem.region(base, (s["end"] + 3) & ~3, "USB-stick mods loader")
    mem.write(base, img)
    mem.w32(LD_POOL, s["ld_open"])
    if link:
        mem.w32(LD_LINK_POOL, link)
    log(f"USB-stick mods loader ({base:#x}; opens XDJMODS/PACK.BIN at every stick mount"
        + ("; and from the other player's stick over LINK)" if link else ")"))


def bake_bjqueue(mem, log):
    """beat-jump retry (GitHub #20 / #22; = install step 5j): a quick or big
    jump the deck is not ready for is done a moment later, not dropped"""
    import perform_pads as PP
    import bjqueue_apply as BA
    if mem.r32(PP.PC0) == 0:
        raise SystemExit("REFUSED: the beat-jump retry needs the PERFORM pads")
    s = _syms("build/bjqueue/bj.syms")
    base, live = s["bj_entry"], mem.r32(PP.HOOK_TOUCH)
    mem.region(base, (s["end"] + 3) & ~3, "beat-jump retry")
    mem.write(base, _blob("build/bjqueue/bj.bin"))
    mem.w32(s["bj_prev"], live)
    for pool, stock, name in BA.POOLS:
        assert mem.r32(pool) == stock, f"beat-jump pool {pool:#x} is not stock"
        mem.w32(pool, s[name])
    mem.w32(PP.HOOK_TOUCH, base)
    log(f"beat-jump retry ({base:#x}, touch chains {live:#x})")


def bake_listinfo(mem, log):
    """BPM + key next to every track in the lists (= install step 5q)"""
    import listinfo as LI
    s = _syms("build/listinfo/li.syms")
    mem.region(LI.BASE, (s["end"] + 3) & ~3, "BPM + key in the lists")
    mem.write(LI.BASE, _blob("build/listinfo/li.bin"))
    assert mem.r32(LI.COL) == LI.COL0, "row call is not stock"
    live = mem.r32(LI.FLUSH)
    mem.w32(s["li_prev"], live)
    mem.w32(LI.COL, s["li_col"])
    mem.w32(LI.FLUSH, LI.BASE)
    log(f"BPM + key in the track lists ({LI.BASE:#x}, display hook chains {live:#x})")


def bake_doubles(mem, log):
    """instant doubles (= install step 5p)"""
    import perform_pads as PP
    s = _syms("build/doubles/db.syms")
    base = s["db_entry"]
    mem.region(base, (s["end"] + 3) & ~3, "instant doubles")
    mem.write(base, _blob("build/doubles/db.bin"))
    for pool, prev, ent in ((FLUSH_POOL, "db_prev", "db_entry"), (PP.HOOK_TOUCH, "db_prev_touch", "db_touch_entry")):
        mem.w32(s[prev], mem.r32(pool))
        mem.w32(pool, s[ent])
    log(f"instant doubles ({base:#x}: hold SYNC)")


def bake_assist(mem, log):
    """set helpers (= install step 5s); which ones: mem.assist"""
    import perform_pads as PP
    s = _syms("build/assist/as.syms")
    base = s["as_entry"]
    mem.region(base, (s["end"] + 3) & ~3, "set helpers")
    mem.write(base, _blob("build/assist/as.bin"))
    mem.w32(s["as_opts"], getattr(mem, "assist", None) or 31)
    for pool, prev, ent in ((FLUSH_POOL, "as_prev", "as_entry"), (PP.HOOK_TOUCH, "as_prev_touch", "as_touch_entry")):
        mem.w32(s[prev], mem.r32(pool))
        mem.w32(pool, s[ent])
    log(f"set helpers ({base:#x})")


def bake_setrec(mem, log):
    """set recorder (= install step 5o)"""
    import perform_pads as PP
    s = _syms("build/setrec/sr.syms")
    base = s["sr_touch_entry"]
    mem.region(base, (s["end"] + 3) & ~3, "set recorder")
    mem.write(base, _blob("build/setrec/sr.bin"))
    for pool, prev, ent in ((PP.HOOK_TOUCH, "sr_prev_touch", "sr_touch_entry"), (0x08D79160, "sr_prev_tick", "sr_tick_entry")):
        mem.w32(s[prev], mem.r32(pool))
        mem.w32(pool, s[ent])
    log(f"set recorder ({base:#x}: XDJMODS/SET.LOG on the stick)")


BAKERS = {"setrec": bake_setrec, "assist": bake_assist, "themes": lambda mem, log: bake_themes(mem, log, getattr(mem, "theme_names", None) or flash_themes()), "fxbig": bake_fxbig, "trackfilter": bake_trackfilter, "titlekey": bake_titlekey, "doubles": bake_doubles, "listinfo": bake_listinfo, "bjqueue": bake_bjqueue, "centre": bake_centre, "phasemeter": bake_phasemeter,
          "hotcue8": bake_hotcue8, "stems": bake_stems,
          "keyshift": bake_keyshift, "touchfx": bake_touchfx,
          "utility": bake_utility}


COPIER_SRC = """
copier:                     ; jobs: {{dst, src (0 = zero-fill), words}}, dst 0 ends
  mov.l @({table:#x},pc),r1
next:
  mov.l @r1+,r2
  tst r2,r2
  bt done
  mov.l @r1+,r3
  mov.l @r1+,r4
  tst r3,r3
  bt zero
copy:
  mov.l @r3+,r0
  mov.l r0,@r2
  add #4,r2
  dt r4
  bf copy
  bra next
  nop
zero:
  mov #0,r0
zl:
  mov.l r0,@r2
  add #4,r2
  dt r4
  bf zl
  bra next
  nop
done:
  rts                       ; the hook we replace is a bare rts
  nop
.pool
"""


def boot_tail(mem, img_len):
    """-> (tail bytes appended to the decoded image, tail address, jobs).
    Tail = boot copier + job table + payloads. Startup (0x08000800) calls
    the EMPTY init hook 0x08CB8714 (rts; nop) through pool 0x080009E0 with
    the caches off (CCR 0x808 just before, 0x105 just after), right after
    the .data copy and before the DSP boot (0x080008EA) and the RTOS. The
    pool points at the copier instead: every region is zero-filled (or
    filled from the firmware bytes it copies), then the collected bytes are
    copied in, and it returns."""
    from shasm import assemble
    tail = BASE + ((img_len + TAIL_ALIGN - 1) & ~(TAIL_ALIGN - 1))
    jobs = [(s, src or 0, (e - s) // 4) for s, e, src, _ in sorted(mem.regions)]
    runs = []
    for s, e, src, _ in sorted(mem.regions):
        diff = sorted(a for a in mem.ram if s <= a < e and mem.ram[a] != mem.baseline(a))
        run = None
        for a in diff:
            if run and a - run[1] <= 32:
                run[1] = a + 1
                continue
            if run:
                runs.append(run)
            run = [a, a + 1]
        if run:
            runs.append(run)
    data = [(a & ~3, bytes(mem.r8(x) for x in range(a & ~3, (b + 3) & ~3)))
            for a, b in runs]
    code = assemble(COPIER_SRC.format(table=0x12345678))
    table = tail + ((len(code) + 15) & ~15)
    code = assemble(COPIER_SRC.format(table=table))
    blobs = bytearray()
    at = table + 12 * (len(jobs) + len(data)) + 4
    for dst, b in data:
        jobs.append((dst, at + len(blobs), len(b) // 4))
        blobs += b
    out = bytearray(code.ljust(table - tail, b"\0"))
    for j in jobs:
        out += struct.pack("<III", *j)
    out += bytes(4) + blobs
    return bytes(out), tail, jobs


SPLASH_OFF, SPLASH_A, SPLASH_B = 0x08102E30, 0x000DC650, 0x000F9B10

# Custom boot logo (1.1). The boot frames draw picture record 0x08102E10:
# 600 x 100 (record word +4 = 0x00640258), RGB565 little-endian, pixels at
# 0x08100000 + SPLASH_B = 0x081F9B10 once the opening frame is re-pointed
# (above). Only a FLASHED update can show it: cable and stick installs run
# after the logo has already been drawn.
LOGO_ADDR, LOGO_W, LOGO_H = 0x08100000 + SPLASH_B, 600, 100
LOGO_STOCK_SHA = "359460ce552307c791d3ae6e8e1b2b410e0c2a2d2cb42517871f7c56057aca48"


def logo_pixels(path):
    """The user's picture fitted into 600 x 100 on black (aspect kept,
    centred) as RGB565 little-endian bytes."""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    im.thumbnail((LOGO_W, LOGO_H), Image.LANCZOS)
    canvas = Image.new("RGB", (LOGO_W, LOGO_H), (0, 0, 0))
    canvas.paste(im, ((LOGO_W - im.width) // 2, (LOGO_H - im.height) // 2))
    out = bytearray()
    for r, g, b in canvas.getdata():
        v = ((r * 31 + 127) // 255) << 11 | ((g * 63 + 127) // 255) << 5 \
            | ((b * 31 + 127) // 255)
        out += struct.pack("<H", v)
    return bytes(out)


def bake_boot_logo(mem, path, log=print):
    stock = bytes(mem.r8(LOGO_ADDR + i) for i in range(LOGO_W * LOGO_H * 2))
    if hashlib.sha256(stock).hexdigest() != LOGO_STOCK_SHA:
        raise SystemExit("REFUSED: the boot logo picture is not the stock one "
                         "(wrong firmware, or a logo is already baked)")
    px = logo_pixels(path)
    for i in range(0, len(px), 4):
        mem.w32(LOGO_ADDR + i, struct.unpack_from("<I", px, i)[0])
    if mem.r32(SPLASH_OFF) == SPLASH_A:          # both boot frames use it
        mem.w32(SPLASH_OFF, SPLASH_B)
    log(f"boot logo: {os.path.basename(path)} (fitted into {LOGO_W}x{LOGO_H})")


def apply_mods(mem, mode="rgb", versions=True, pads=True, log=print,
               extras=()):
    import rgb_overview as RO
    import rgb_detail as RD
    import vredirect as VR
    import mysettings as MS
    bake_artguard(mem, log)
    for a, b in RO.plan(RO.MODES[mode])[1]:
        mem.w8(a, b)
    log(f"overview waveform: {mode} (+ snapshot routine)")
    if "centre" not in extras:
        # its colour module lives outside the image (boot-copied only
        # when baked as an extra): keep the stock blue centre
        log("centre waveform: stock")
    if versions:
        assert mem.r32(VR.HOOK) == VR.FREAD, "version hook not stock"
        for a, b in VR.plan():
            mem.w8(a, b)
        log("key/stem version switching")
    # 1.0: the mod settings live in the stock UTILITY list (extra
    # "utility", always baked below); no MY SETTINGS rows
    if pads:
        import perform_pads as PP
        # Only bake the tabs whose mods are in this file (the installer
        # writes the same byte over USB); 0 keeps every tab.
        # TOUCH FX takes the KEY SHIFT slot (DSP_EXCLUSIVE), so that slot
        # must NOT be marked hidden when touchfx is baked -- otherwise the
        # pads believe the slot is dead while the Touch FX tab still draws
        # and still takes taps (emu gate: "hidden tabs do nothing").
        # 1.4: the TOUCH FX engine also carries key shift (fx.c FX_KEY), so
        # with touchfx the KEY SHIFT tab stays and TOUCH FX writes the word.
        bits = PP.featbits("keyshift" not in extras and "touchfx" not in extras,
                           "stems" not in extras, "touchfx" in extras)
        PP.install(mem, bits)
        log("PERFORM pads (BEAT JUMP"
            + (" / KEY SHIFT" if "keyshift" in extras else "")
            + (" / TOUCH FX" if "touchfx" in extras else "")
            + (" / STEMS" if "stems" in extras else "") + " tabs)")
        # Boot logo: the opening frame draws picture record 0x08102E10
        # (600x100, offset 0xDC650 from 0x08100000 = 0x081DC650), whose top
        # 12 rows ARE the pads' code area -> one frame of noise in a flashed
        # / emulator image (the cable install writes the pads after boot).
        # Point that record at the logo every later frame draws (0xF9B10).
        if mem.r32(SPLASH_OFF) == SPLASH_A:
            mem.w32(SPLASH_OFF, SPLASH_B)
            log("boot logo: opening frame uses the clean logo picture")
        if "hotcue8" not in extras and isinstance(mem, SplitMem):
            # the HOT CUE re-tap reads hc_next at HC_BASE+4: power-on RAM
            # is not guaranteed zero, so give it the zero it expects
            mem.region(PP.HC_BASE, PP.HC_BASE + 16, "hot cue entry table (zero)")
    if isinstance(mem, SplitMem) and "utility" not in extras:
        extras = tuple(extras) + ("utility",)    # the only settings menu
    bad = [e for e in extras if e not in BAKERS]
    if bad:
        raise SystemExit(f"REFUSED: unknown extra(s) {bad}; known: {list(BAKERS)}")
    if extras and not isinstance(mem, SplitMem):
        raise SystemExit("REFUSED: extras need the boot copier (SplitMem)")
    if all(e in extras for e in DSP_EXCLUSIVE):
        raise SystemExit("REFUSED: tick TOUCH FX only: since 1.4 its engine carries key shift too")
    if not pads and set(extras) & {"hotcue8", "stems", "touchfx"}:
        raise SystemExit("REFUSED: 8 hot cues / live stems need the PERFORM pads")
    if "fxbig" in extras and "touchfx" not in extras:
        raise SystemExit("REFUSED: the big effects engine needs TOUCH FX")
    mem.fxbig = "fxbig" in extras
    for e in EXTRAS:                    # fixed order: pm chains pads, hc chains pm
        if e in extras:
            BAKERS[e](mem, log)


LOOK_CLOCK = 0x5AC10C4B


def bake_look(mem, look, log):
    """EMULATOR ONLY (no room in the flash): the new player + PERFORM
    screens, in front of every other screen mod (= install step 5w)"""
    sys.path.insert(0, _path("tools/viewengine"))
    import emuinst
    import viewengine_apply as VA
    mem.region(VA.CODE2, VA.AREA[0], "new look: engine, part 2")
    mem.region(VA.AREA[0], VA.PACKED, "new look: engine + player screen")
    mem.region(VA.DATA7, VA.DATA7 + VA.ROOM7, "new look: PERFORM screen")
    mem.region(VA.DATA8, VA.DATA8 + VA.ROOM8, "new look: menu pages")
    emuinst.install(mem, look, d=_path("build/viewengine"), clock=False)
    # the emulator puts the time of day here when it starts (emu/qemu_app.py);
    # until then the value reads as "no clock"
    mem.w32(emuinst.syms(_path("build/viewengine"))["ve_clk_s"], LOOK_CLOCK)
    log("new look" + (f": {look}" if isinstance(look, str) else ": custom"))


def mods_image(dec, mode="rgb", versions=False, pads=True,
               extras=tuple(e for e in EXTRAS if e not in ("touchfx", "fxbig", "trackfilter", "titlekey", "themes", "assist", "setrec")), log=print,
               themes=False, theme_start=None, theme_names=None,
               boot_logo=None, look=None):
    """The decoded firmware image (block 1, as the deck runs it) with the
    mods baked in exactly as a permanent update would carry them -- the
    boot copier included -- for an emulator that boots the image directly
    (the QEMU engine's "With mods", emu/qemu_app.py). No compression, no
    update container, nothing written."""
    dec = bytearray(dec)
    mem = SplitMem(dec)
    apply_mods(mem, mode, versions, pads, log, extras)
    if themes:              # after the pads: their art is themed too
        bake_themes(mem, log, theme_names, theme_start)
    if boot_logo:
        bake_boot_logo(mem, boot_logo, log)
    if look and look != "classic":
        bake_look(mem, look, log)
    if mem.regions:
        tail, at, jobs = boot_tail(mem, len(dec))
        mem.w32(ENTRY_POOL, at)
        dec += bytes(at - BASE - len(dec)) + tail
    return bytes(dec)


def build(stock, out, mode="rgb", banner="1.16", versions=True,
          pads=True, log=print, extras=(), stick_loader=False,
          stock_only=False, boot_logo=None, main_only=False, english=False, theme_names=None, assist=0):
    """the PERFORM pads always bring their beat-jump retry along (until 2.2 only
    the cable and stick installs had it) -- unless a full file has no room left
    for its ~1 KB"""
    a = (stock, out, mode, banner, versions, pads, log)
    k = dict(stick_loader=stick_loader, stock_only=stock_only, boot_logo=boot_logo, main_only=main_only, english=english, theme_names=theme_names, assist=assist)
    extras = tuple(extras)
    if pads and not stick_loader and not stock_only and "bjqueue" not in extras:
        try:
            return _build(*a, extras + ("bjqueue",), **k)
        except SystemExit as e:
            if "does not fit" not in str(e):
                raise
            if "fxbig" in extras:
                log("NOTE: no room left for TOUCH FX's presets and ECHO OUT; building without them. "
                    "Leave out one mod to get them.")
                k["no_presets"] = True
        try:
            return _build(*a, extras + ("bjqueue",), **k)
        except SystemExit as e:
            if "does not fit" not in str(e):
                raise
            log("NOTE: no room left for the beat-jump retry (quick 32 / 64 jumps can be missed); "
                "building without it. Leave out one mod to get it.")
    return _build(*a, extras, **k)


def _build(stock, out, mode, banner, versions, pads, log, extras,
           stick_loader, stock_only, boot_logo, main_only, english=False, theme_names=None, assist=0, no_presets=False):
    h = hashlib.sha256(open(stock, "rb").read()).hexdigest()
    if h != OFFICIAL:
        raise SystemExit("REFUSED: not the official XDJ-700 v1.15 update file")
    if not re.fullmatch(r"\d\.\d\d", banner) or banner == "1.15":
        raise SystemExit("REFUSED: banner must look like 1.16 and differ from 1.15")
    raw, secs = fwtool.parse(stock)
    main = secs[0]
    hdr, ln = max(main.blocks(), key=lambda t: t[1])
    dec = bytearray(L.decode(bytes(main.img[hdr + 4:hdr + 4 + ln])))
    stock_dec = bytes(dec)
    mem = SplitMem(dec)
    mem.theme_names, mem.assist, mem.no_presets = theme_names, assist, no_presets
    if stock_only:
        # A genuinely stock file: nothing of ours at all, not even the UTILITY
        # rows. "Nothing ticked" was not enough -- it still baked the utility
        # table and the boot copier (1,796 image bytes on 2026-11-07), so a
        # deck "restored" that way still carries our code. Here the image is
        # Pioneer's own and the only difference is the version number, which
        # is what makes a deck that reports 1.16 accept it.
        if stick_loader or extras or boot_logo:
            raise SystemExit("REFUSED: --stock takes no other mod options")
        log("no mods: stock firmware, only the version number changes "
            "(mode / pads / versions are ignored)")
    elif stick_loader:
        # stock + loader only: the stick's pack was recorded on a stock deck
        # and checks stock values before it writes anything
        bake_stickloader(mem, log)
    else:
        apply_mods(mem, mode, versions, pads, log, extras)
        if english:
            trim_languages(mem, log)
    if boot_logo:
        bake_boot_logo(mem, boot_logo, log)
    if mem.regions:
        if (mem.r32(ENTRY_POOL) != ENTRY_STUB or mem.r16(ENTRY_STUB) != 0x000B
                or mem.r16(ENTRY_STUB + 2) != 0x0009):
            raise SystemExit("REFUSED: startup init hook is not the stock empty function")
        tail, at, jobs = boot_tail(mem, len(dec))
        mem.w32(ENTRY_POOL, at)
        dec += bytes(at - BASE - len(dec)) + tail
        for d, s_, n in jobs[:len(mem.regions)]:
            name = next(r[3] for r in mem.regions if r[0] == d)
            log(f"  boot copier: {name}: {d:#x}..{d + 4 * n:#x} "
                f"{'zeroed' if not s_ else f'from {s_:#x}'}")
        log(f"boot copier + {len(jobs)} jobs at {at:#x} "
            f"(+{len(tail):,} B on the end of the image)")
    assert dec[VERSION_AT:VERSION_AT + 4] == b"1.15", "version record not found"
    dec[VERSION_AT:VERSION_AT + 4] = banner.encode()
    changed = sum(1 for a, b in zip(dec, stock_dec) if a != b)
    log(f"{changed:,} bytes of the firmware image changed")
    log("compressing (about 30 s) ...")
    st = L.encode(bytes(dec))
    if L.decode(st) != bytes(dec):
        raise SystemExit("REFUSED: encoder round-trip failed")
    room = len(main.img) - (hdr + 4 + 2)
    log(f"compressed block: {ln:,} -> {len(st):,} bytes ({len(st) - ln:+,}); "
        f"{room - len(st):,} B of flash slot left")
    if len(st) > room:
        raise SystemExit(f"REFUSED: does not fit the flash slot ({len(st) - room:,} B "
                         f"over) -- leave out some extras" + ("" if english else ", or keep only English (77 KB more room)"))
    main.write_block(hdr, ln, st)          # refuses if it does not fit
    old = main.pre
    main.pre = re.sub(r"(MAINVer)[0-9.]+", lambda m: m.group(1) + banner, main.pre, count=1)
    if main.pre == old:
        raise SystemExit("REFUSED: update banner not found")
    if main_only:
        # 2026-12-07: XDJ700M.UPD = the MAIN section alone, no size header,
        # no PANL section. The 700's update reader (FUN_08dd62f8, name table
        # 0xA80F1C90.. "XDJ700G/D/M/P.UPD", "XDJ700.UPD") takes it as one
        # section, so the button panel's own chip is never erased or
        # reprogrammed -- a full XDJ700.UPD always does that at the end
        # (format + panel facts: the 700 EVO project's notes; name table
        # re-read in our image). Untested by this project on a deck.
        open(out, "wb").write(secs[0].emit())
    else:
        open(out, "wb").write(fwtool.assemble(secs))
    # ---- verify the written file
    if main_only:
        raw_out = open(out, "rb").read()
        if not raw_out.startswith(b"XDJ-700     MAINVer" + banner.encode()) or b"XDJ-700     PANL" in raw_out:
            raise SystemExit("REFUSED: main-only file does not start with the MAIN header")
        chk = [fwtool.Section(raw_out)]
    else:
        _, chk = fwtool.parse(out)
    if not all(okb for *_, okb in chk[0].check_blocks()):
        raise SystemExit("REFUSED: block checksum mismatch in the written file")
    h2, l2 = max(chk[0].blocks(), key=lambda t: t[1])
    if L.decode(bytes(chk[0].img[h2 + 4:h2 + 4 + l2])) != bytes(dec):
        raise SystemExit("REFUSED: written file does not decode to the intended image")
    s_raw, s_secs = fwtool.parse(stock)
    sh, sl = min(s_secs[0].blocks(), key=lambda t: t[0])
    if bytes(chk[0].img[:sh + 4 + sl + 2]) != bytes(s_secs[0].img[:sh + 4 + sl + 2]):
        raise SystemExit("REFUSED: boot stub / block 0 changed")
    if not main_only and chk[1].emit() != s_secs[1].emit():
        raise SystemExit("REFUSED: PANL section changed")
    if main_only and chk[0].emit() != raw_out:
        raise SystemExit("REFUSED: main-only file does not re-read exactly")
    log(f"written {out}: checksums OK, decodes exactly, boot stub + block 0 "
        + ("identical to stock, MAIN only (the panel is not touched)" if main_only
           else "+ PANL identical to stock") + f", banner {banner}")
    return out


EXTRA_HOMES = {"centre": 0x098A0000, "hotcue8": 0x09790000,
               "phasemeter": 0x09798000, "stems": 0x09836000,
               "keyshift": KS_COPY, "touchfx": 0x09844000, "utility": 0x09794000,
               "bjqueue": 0x09792700, "listinfo": 0x09960000, "doubles": 0x0995C000,
               "trackfilter": 0x09940000, "titlekey": 0x0976F000, "fxbig": 0x09800000,
               "themes": 0x09770000, "hcpad": 0x09793000, "assist": 0x098A4000, "setrec": 0x098A6000}
EXTRA_SYMS = {"centre": "build/centre/cw.syms", "hotcue8": "build/hotcue8/hc.syms",
              "phasemeter": "build/phasemeter/pm.syms",
              "stems": "build/stems/sm.syms", "keyshift": "build/keyshift/ks.syms",
              "touchfx": "build/touchfx/tfx.syms",
              "utility": "build/utility/ut.syms", "bjqueue": "build/bjqueue/bj.syms",
              "listinfo": "build/listinfo/li.syms",
              "doubles": "build/doubles/db.syms", "trackfilter": "build/trackfilter/tf.syms",
              "titlekey": "build/titlekey/tk.syms", "fxbig": "build/fxe/kshb.syms",
              "themes": "build/themesw/ts.syms", "hcpad": "build/hcpad/hp.syms", "assist": "build/assist/as.syms", "setrec": "build/setrec/sr.syms"}


def baked_jobs(dec):
    """the boot copier's job table read back out of a decoded image ->
    (jobs, {extra: syms}) -- ([], {}) for a build without the copier"""
    pool = struct.unpack_from("<I", dec, ENTRY_POOL - BASE)[0]
    if pool == ENTRY_STUB:
        return [], {}
    w = struct.unpack_from("<H", dec, pool - BASE)[0]
    assert w >> 12 == 0xD, "copier does not start with its table load"
    table = struct.unpack_from("<I", dec, ((pool + 4) & ~3) + (w & 0xFF) * 4 - BASE)[0]
    jobs, p = [], table
    while struct.unpack_from("<I", dec, p - BASE)[0]:      # dst 0 = end
        jobs.append(struct.unpack_from("<III", dec, p - BASE))
        p += 12
    homes = {d for d, s, n in jobs if s and not KS_IMG <= s < KS_IMG + KS_IMG_LEN} | \
        {d for d, s, n in jobs if s == KS_IMG}         # extras = homes that get bytes
    extras = {e: _syms(EXTRA_SYMS[e]) for e, h in EXTRA_HOMES.items() if h in homes}
    if "touchfx" in extras:             # the DSP copy then carries fx.bin
        extras.pop("keyshift", None)
    return jobs, extras


def extras_checks(m, dec, jobs, extras, log):
    """after a cold boot: every byte the copier placed is still there (code,
    chained pointers, DSP program copy), the pools point at it, and -- with
    the real DSP modelled -- the DSP runs the key-shift build it booted"""
    import perform_pads as PP
    out = []
    if not jobs:
        return out
    ram = m.mem.r_block
    want = {}                                  # copier replayed: dst -> bytes
    for d, s, n in jobs:
        if s:
            want.update(zip(range(d, d + 4 * n), dec[s - BASE:s - BASE + 4 * n]))
    bad = []
    ut = extras.get("utility", {})
    used = (ut["ut_stn"], ut["ut_start"] + 4) if "ut_start" in ut else (0, 0)
    alive = set()                              # words the deck itself changes from power-on
    kb = _syms("build/fxe/kshb.syms") if "fxbig" in extras else {}
    if kb:
        t = extras["touchfx"]
        for a, n in ((kb["ksh_flag"], 4), (kb["ksh_status"], 4), (kb["ksh_tries"], 4), (kb["ksh_dbg"], 64),
                     (t["tfx_engine"], 4), (t["tfx_live"], 4), (t["tfx_ver"], 4)):
            alive.update(range(a, a + n))
    if "setrec" in extras:
        alive.update(range(extras["setrec"]["sr_state"], extras["setrec"]["sr_state"] + 4))
    if "assist" in extras:
        alive.update(range(extras["assist"]["as_msg"], extras["assist"]["as_msg"] + 4))
    for d, s, n in jobs:
        if not s:
            continue
        got = bytes(ram(d, 4 * n))
        diff = [i for i in range(4 * n) if got[i] != want[d + i]
                and not used[0] <= d + i < used[1] and d + i not in alive]     # (starting settings: counted and cleared once taken)
        if diff:
            bad.append(f"{d:#x}+{diff[0]:#x} ({len(diff)} B)")
    out.append((f"boot copier: {len(jobs)} jobs, every copied byte intact"
                + (f" -- CHANGED: {', '.join(bad[:6])}" if bad else ""), not bad))
    def walk(first, links):
        """(what the hook points at, then what each of ours passes on to)"""
        hops = {extras[k][e]: extras[k][q] for k, e, q in links if k in extras}
        c = [first]
        while c[-1] in hops and len(c) < 12:
            c.append(m.mem.r32(hops[c[-1]]))
        return c, [extras[k][e] for k, e, q in links if k in extras]

    pads_baked = struct.unpack_from("<I", dec, PP.PC0 - BASE)[0] != 0
    # the last baked is first; the big engine's one-shot has taken itself off again
    chain, want_chain = walk(m.mem.r32(FLUSH_POOL), (
        ("assist", "as_entry", "as_prev"), ("doubles", "db_entry", "db_prev"), ("listinfo", "li_entry", "li_prev"),
        ("titlekey", "tk_entry", "tk_prev"), ("trackfilter", "tfs_flush_entry", "tfs_prev_flush"),
        ("hotcue8", "hc_entry", "hc_prev"), ("phasemeter", "pm_entry", "pm_prev")))
    log("  flush chain: " + " -> ".join(f"{x:#x}" for x in chain))
    out.append(("flush hook chain (every mod that draws, in order)",
                chain == want_chain + [PP.hooks()[1][2] if pads_baked else PP.ORIG_BLIT]))
    if "utility" in extras:
        import utility as U
        t = extras["utility"]["ut_tab"]
        out.append((f"UTILITY table pools + count {U.STOCK_N + U.NOURS}",
                    all(m.mem.r32(p) == t for p in U.POOLS)
                    and m.mem.r32(U.COUNT) == U.STOCK_N + U.NOURS))
    if "stems" in extras:
        out.append(("stems read hook", m.mem.r32(0x08D5FFA8) == extras["stems"]["sm_fread"]))
        if "sm_poll_entry" in extras["stems"]:
            out.append(("stems fast-mute poll hook",
                        m.mem.r32(STEMS_POLL) == extras["stems"]["sm_poll_entry"]))
    eng = "keyshift" if "keyshift" in extras else "touchfx" if "touchfx" in extras else None
    touch, want_touch = walk(m.mem.r32(TFX_TOUCH), (
        ("setrec", "sr_touch_entry", "sr_prev_touch"), ("assist", "as_touch_entry", "as_prev_touch"), ("doubles", "db_touch_entry", "db_prev_touch"), ("bjqueue", "bj_entry", "bj_prev"),
        ("titlekey", "tk_touch_entry", "tk_prev_touch"), ("trackfilter", "tfs_touch_entry", "tfs_prev_touch"),
        ("touchfx", "tfx_touch_entry", "tfx_prev_touch"), ("hcpad", "hp_touch_entry", "hp_prev_touch"), ("hotcue8", "hc_tentry", "hc_tprev")))
    log("  touch chain: " + " -> ".join(f"{x:#x}" for x in touch))
    if want_touch:
        out.append(("touch hook chain (every mod that is tapped, in order)", touch[:-1] == want_touch
                    and touch[-1] == (PP.hooks()[0][2] if pads_baked else 0x08DD0128)))
    if "bjqueue" in extras:
        import bjqueue_apply as BA
        out.append(("beat-jump retry: the deck's two range checks",
                    all(m.mem.r32(p) == extras["bjqueue"][n] for p, _, n in BA.POOLS)))
    if "touchfx" in extras:
        out.append(("TOUCH FX draws behind the pads",
                    m.mem.r32(PP.pbo_lit()) == extras["touchfx"]["tfx_flush_entry"]))
    if kb:
        eng, d = None, getattr(m.mem.dev, "dspemu", None)
        st = m.mem.r32(kb["ksh_status"])
        out.append((f"big effects engine: one-shot ran and took itself off (status {st})",
                    m.mem.r32(FLUSH_POOL) != kb["ksh_entry"] and m.mem.r32(kb["ksh_flag"]) == 0))
        if d is not None:
            top, stub = _blob("build/fxe/fxe.bin"), _blob("build/fxe/stub.bin")
            got = lambda a, n: b"".join(d.bus.read(a + i, 4).to_bytes(4, "little") for i in range(0, n, 4))   # noqa: E731
            out.append(("big effects engine: in the audio chip, switched on, TOUCH FX knows",
                        st == 1 and got(0xC1F40000, len(top) & ~3) == top[:len(top) & ~3]
                        and got(0xC005F4C0, len(stub) & ~3) == stub[:len(stub) & ~3]
                        and d.bus.read(0xC0000000 + KS_CALL_OFF, 4) == ks_newcall()
                        and m.mem.r32(extras["touchfx"]["tfx_engine"]) == 2 and not d.error))
    if eng:
        out.append((f"{eng}: DSP boot reads the patched copy",
                    m.mem.r32(KS_POOL_SRC) == KS_COPY | 0xA0000000 and
                    m.mem.r16(KS_NOP_SITE) == 0x0009))
        d = getattr(m.mem.dev, "dspemu", None)
        if d is not None:
            ks, pbuf = ks_parts(eng)
            call = d.bus.read(0xC0000000 + KS_CALL_OFF, 4)
            land = bytes(d.bus.read(0xC005F4C0 + i, 1) for i in range(len(ks)))
            p0 = d.bus.read(KS_PADDR[0], 4)
            log(f"  DSP DDR: call {call:#010x} (want {ks_newcall():#010x}), "
                f"ks code {'present' if land == ks else 'MISSING'}, "
                f"staging load {p0:#010x}, dsp err={d.error}")
            out.append((f"{eng}: the real DSP booted the patched program",
                        call == ks_newcall() and land == ks and p0 != KS_POLD[0]
                        and not d.error))
    return out


def stick_loader_check(m, dec, log=print):
    """Loader-only build, booted from reset: the loader is in RAM and armed,
    and (with PACK=... set) a stick carrying that pack mounts and the pack
    is applied in full."""
    import tempfile
    from emu.usbdisk import open_disk
    from emu.usbhost import MassStorage
    s = _syms("build/usbloader/ld.syms")
    img = _blob("build/usbloader/ld.bin")
    mem = m.mem
    ok = True
    checks = [("loader copied to RAM", bytes(mem.r8(s["ld_head"] + i)
                                            for i in range(len(img))) == img),
              ("open pool armed", mem.r32(LD_POOL) == s["ld_open"]),
              ("LINK setter pool armed", mem.r32(LD_LINK_POOL) ==
               (s["ld_link"] if "ld_link" in s else LD_STOCK_SETTER)),
              ("nothing else changed: overview hook stock",
               mem.r32(0x08DBC5C8) == 0x08C2C984)]
    for name, c in checks:
        log(("  ok   " if c else "  FAIL ") + name)
        ok &= c
    pack = os.environ.get("PACK")
    if pack:
        d = tempfile.mkdtemp(prefix="ldupd_")
        os.makedirs(os.path.join(d, "PIONEER"))
        open(os.path.join(d, "PIONEER", "MYSETTING.DAT"), "wb").write(b"\0" * 160)
        os.makedirs(os.path.join(d, "XDJMODS"))
        p = open(pack, "rb").read()
        open(os.path.join(d, "XDJMODS", "PACK.BIN"), "wb").write(p)
        u = m.mem.dev._usb()
        if u.stick is not None:
            u.unplug()
            m.cpu.run(limit=20_000_000)
        disk = open_disk(d)
        m.mem.dev.usb_disk = disk
        u.stick = MassStorage(disk)
        st = s["ld_state"]
        # run until the loader reports a result (3 refused / 4 done) or 6e9
        # steps; a big pack decoding is allowed its time, and the result
        # below says WHERE it stopped instead of a bare "status 0"
        for _ in range(24):
            m.cpu.run(limit=250_000_000)
            if mem.r32(st + 8) in (3, 4):
                break
        (calls, status, tries, applied, bad, why, nbytes) = (
            mem.r32(st + 4), mem.r32(st + 8), mem.r32(st + 12), mem.r32(st + 16),
            mem.r32(st + 20), mem.r32(st + 24), mem.r32(st + 28))
        n = struct.unpack_from("<H", p, 10)[0]
        log(f"       loader: calls {calls} tries {tries} status {status} why {why} "
            f"bad entry {bad} bytes read {nbytes} of {len(p)}")
        if status == 0:
            log("       " + ("the stick's files were never opened through the loader"
                            if not calls else
                            "the loader started on the file and never finished it"))
        c = status == 4 and applied == n
        log(("  ok   " if c else "  FAIL ") +
            f"stick pack applied at mount: status {status} (4 = done), {applied}/{n} records")
        ok &= c
    return ok, None


def emu_check(upd, steps=6_000_000_000, log=print):
    """Boot the built file FROM RESET in the emulator (the deck's own boot
    stub decompresses + checks it), then confirm the mods are live in RAM
    with nothing installed over USB, and the main screen came up."""
    from emu import fw as F
    from emu.machine import Machine
    from emu import panl
    raw, main, panl_sec = F.load_upd(upd)
    m = Machine(F.flash_image(main))
    m.mem.dev.panel_frame = panl.build_frame()
    done = 0
    while done < steps:
        m.cpu.run(limit=500_000_000)
        done += 500_000_000
    dec = F.decode_block1(main)[2]
    if struct.unpack_from("<I", dec, LD_POOL - BASE)[0] != LD_STOCK_OPEN:
        return stick_loader_check(m, dec, log)
    import rgb_overview as RO
    import rgb_detail as RD
    import vredirect as VR
    import mysettings as MS
    ok = True
    jobs, extras = baked_jobs(dec)
    # A --stock file bakes nothing of ours, so every hook must read exactly
    # what the image itself says. Demanding our cave here made a genuine
    # restore file fail its own boot test (2026-11-07, "overview hook").
    stock_file = not jobs and not extras

    def from_image(pool):
        return struct.unpack_from("<I", dec, pool - BASE)[0]

    checks = [("overview hook",
               m.mem.r32(RO.HOOK_POOL) == (from_image(RO.HOOK_POOL)
                                           if stock_file else RO.CAVE)),
              ("audio read hook as built (versions / stems / stock)",
               m.mem.r32(VR.HOOK) == struct.unpack_from("<I", dec, VR.HOOK - BASE)[0]
               in (VR.VCAVE, VR.FREAD, extras.get("stems", {}).get("sm_fread"))),
              ("MY SETTINGS left stock", all(m.mem.r32(p) == o for p, o, n in MS.hooks()))]
    if "centre" in extras:
        checks.append(("centre colour hook", m.mem.r32(RD.POOL) == RD.DCAVE))
    else:
        checks.append(("centre stock", m.mem.r32(RD.POOL) == RD.PALETTE))
    checks += extras_checks(m, dec, jobs, extras, log)
    for name, c in checks:
        log(("  ok   " if c else "  FAIL ") + name + " live after boot")
        ok &= c
    if os.environ.get("SAVE"):                 # booted snapshot for further tests
        m.save(os.environ["SAVE"])
        log(f"  saved {os.environ['SAVE']}")
    sys.path.insert(0, "tools")
    from ghosttap_emu import fb_png
    shots = os.environ.get("XDJ_SHOTS", "screenshots/permanent")
    os.makedirs(shots, exist_ok=True)
    fb_png(m, os.path.join(shots, "booted.png"))
    import numpy as np
    from PIL import Image
    a = np.array(Image.open(os.path.join(shots, "booted.png")).convert("L"))
    drawn = int((a > 40).sum())
    log(f"  {'ok  ' if drawn > 20000 else 'FAIL'} main screen drawn ({drawn:,} lit px)")
    ok &= drawn > 20000
    if "utility" in extras:
        # hold MENU = UTILITY, scroll to the end: our rows get drawn
        ut = extras["utility"]
        m.mem.dev.panel_frame = panl.build_frame(keys=["MenuUtility"])
        m.cpu.run(limit=200_000_000)
        m.mem.dev.panel_frame = panl.build_frame()
        m.cpu.run(limit=60_000_000)
        for _ in range(20):
            m.mem.w16(panl.ROTARY_COUNTER, (m.mem.r16(panl.ROTARY_COUNTER) + 1) & 0xFFFF)
            m.cpu.run(limit=8_000_000)
        m.cpu.run(limit=20_000_000)
        fb_png(m, os.path.join(shots, "utility.png"))
        if os.environ.get("START"):            # START="brake=4x,.." = what it was built with
            import start_settings as SS
            good = SS.check_deck(m.mem, SS.parse(os.environ["START"]))
            log(f"  {'ok  ' if good else 'FAIL'} starting settings taken")
            ok &= good
        drew = m.mem.r32(ut["ut_draws"]) > 0
        log(f"  {'ok  ' if drew else 'FAIL'} UTILITY shows the mod rows "
            f"({m.mem.r32(ut['ut_draws'])} draws)")
        ok &= drew
        m.mem.dev.panel_frame = panl.build_frame(keys=["MenuUtility"])   # close
        m.cpu.run(limit=12_000_000)
        m.mem.dev.panel_frame = panl.build_frame()
        m.cpu.run(limit=60_000_000)
    # PERFORM smoke on the baked pads (no track needed): open by touch,
    # every tab, one jump-pad tap; nothing may fault
    import perform_pads as PP
    e0 = m.exc_total

    def touch(p, hold=3_000_000, after=3_000_000):
        m.mem.dev.panel_frame = panl.build_frame(touch=p)
        m.cpu.run(limit=hold)
        m.mem.dev.panel_frame = panl.build_frame()
        m.cpu.run(limit=after)
        for _ in range(40):                       # press + release settle
            if m.mem.r8(PP.PST) == 0 and m.mem.r32(PP.ZSTATE) == 0x1E:
                break
            m.cpu.run(limit=500_000)

    touch((709, 37))
    opened = m.mem.r32(0x0BA371D4) == 7
    log(f"  {'ok  ' if opened else 'FAIL'} PERFORM opens by touch")
    ok &= opened
    pads_baked = struct.unpack_from("<I", dec, PP.PC0 - BASE)[0] != 0
    if not pads_baked:
        # no PERFORM pads in this build: the stock PERFORM screen must open
        # and stay stock (no fault) -- there are no tabs to switch
        touch((709, 37))
        stock = m.exc_total == e0 and m.mem.r8(PP.PST + 2) == 0
        log(f"  {'ok  ' if stock else 'FAIL'} stock PERFORM, no exceptions "
            f"({m.exc_total - e0} new)")
        ok &= stock
        return ok, m
    featb = m.mem.r8(PP.FEATB)       # PP.FEATB (PST+5 = the drawn-state word)
    visible = [k for k in range(4)
               if k < 2 or not (featb & (1 << (k - 2)))]
    for k in visible:
        touch((PP.TAB_X + PP.TAB_W // 2, PP.TAB_Y[k] + PP.TAB_H // 2))
        log(f"      tab{k}: mode={m.mem.r8(PP.PST + 2)} latch={m.mem.r8(PP.PST)} "
            f"zone={m.mem.r32(PP.ZSTATE):#x}")
    tabs = m.mem.r8(PP.PST + 2) == visible[-1]
    log(f"  {'ok  ' if tabs else 'FAIL'} chosen tabs switch "
        f"(FEATB {featb:#x}: {' '.join(map(str, visible))})")
    ok &= tabs
    hidden = [k for k in range(4) if k not in visible]
    for k in hidden:
        touch((PP.TAB_X + PP.TAB_W // 2, PP.TAB_Y[k] + PP.TAB_H // 2))
    quiet = m.mem.r8(PP.PST + 2) == visible[-1]
    if hidden:
        log(f"  {'ok  ' if quiet else 'FAIL'} hidden tabs do nothing")
    ok &= quiet
    touch((200, 263))
    clean = m.exc_total == e0
    log(f"  {'ok  ' if clean else 'FAIL'} pad tap, no exceptions "
        f"({m.exc_total - e0} new)")
    ok &= clean
    return ok, m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--mode", default="rgb", choices=["rgb", "3band", "blue"])
    ap.add_argument("--banner", default="1.16")
    ap.add_argument("--main-only", action="store_true",
                    help="write XDJ700M.UPD: the MAIN section only, so the "
                         "button panel is never reflashed (name the file XDJ700M.UPD)")
    ap.add_argument("--no-pads", action="store_true")
    ap.add_argument("--no-versions", action="store_true")
    ap.add_argument("--extras", default="",
                    help="comma list of mods copied to RAM at boot: "
                         + ",".join(EXTRAS) + " (or 'all')")
    ap.add_argument("--emu", action="store_true", help="boot-test a built file")
    ap.add_argument("--english", action="store_true",
                    help="keep only the English messages (the deck has them in 18 "
                         "languages): 77 KB more room for mods")
    ap.add_argument("--assist", type=int, default=0, help="which set helpers the `assist` extra switches on (1 + 2 + 4 + 8 + 16)")
    ap.add_argument("--themes", default="", help="names for the `themes` extra, comma separated (default: three)")
    ap.add_argument("--stick-loader", action="store_true",
                    help="stock firmware + the USB-stick mods loader only "
                         "(mods then come from XDJMODS/PACK.BIN on the stick)")
    ap.add_argument("--stock", action="store_true",
                    help="genuinely stock firmware with only the version number "
                         "changed -- the way back from a modded build")
    ap.add_argument("--boot-logo", metavar="PICTURE",
                    help="your own boot logo (any image; fitted into 600x100 "
                         "on black). Only a flashed update shows it")
    ap.add_argument("--i-know-flashing-can-brick", action="store_true",
                    help="REQUIRED to write a file: flashing the wrong file, "
                         "or losing power mid-flash, can leave the deck "
                         "needing a service centre")
    ap.add_argument("--start", default="",
                    help="the UTILITY choices the deck starts with every time, e.g. "
                         "brake=4x,keys=camelot (tools/start_settings.py; no theme here)")
    a = ap.parse_args()
    if a.start:
        import start_settings as SS
        try:
            d = SS.parse(a.start)
        except ValueError as e:
            sys.exit(f"STOP: {e} - nothing written.")
        for k in ("theme", "night"):           # neither themes nor the looks are in an update file
            d.pop(k, None)
        a.start = SS.text(d)
        os.environ["XDJ_UPD_START"] = str(SS.word(d, a.mode)) if d else ""
    if a.emu:
        ok, _ = emu_check(a.files[0])
        print("RESULT:", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    if not a.i_know_flashing_can_brick:
        ap.error("refusing to write: re-run with --i-know-flashing-can-brick "
                 "after reading the warnings at the top of this tool")
    extras = EXTRAS if a.extras == "all" else tuple(x for x in a.extras.split(",") if x)
    build(a.files[0], a.files[1], a.mode, a.banner,
          not a.no_versions, not a.no_pads, extras=extras,
          stick_loader=a.stick_loader, stock_only=a.stock,
          boot_logo=a.boot_logo, main_only=a.main_only, english=a.english,
          theme_names=[x for x in a.themes.split(",") if x] or None, assist=a.assist)
    print("RESULT: built. Boot-test it: permanent_build.py --emu", a.files[1],
          "(builds of this family have been flashed on real decks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
