#!/usr/bin/env python3
"""hide_beats_test.py -- UTILITY > BPM + PHASE METER = HIDE.

Runs the REAL compiled code (ve.elf, pm.elf, ut.elf) on a bare SH-4 with
made-up values -- no firmware, no deck. Checks, for every look (dark + light,
player + PERFORM) and for the deck's own screen:
  HIDE takes away the BPM numbers, their labels and the beat meters, nothing else;
  SHOW brings back exactly the picture there was.
Needs the SH compiler and the three modules built (build.sh of phasemeter,
viewengine, utility).
Run: .venv/bin/python tools/hide_beats_test.py [LOOK ...] [--png DIR]
"""
import os
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path[:0] = [".", "tools", "tools/viewengine"]
import numpy as np                                 # noqa: E402
from PIL import Image                              # noqa: E402
import mysettings as MS                            # noqa: E402
from viewengine_wavematch_test import Mem, SH4, MAGIC, MD, BL   # noqa: E402

BLOB, LAY, STACK, NOW, STUB = 0x0A000000, 0x0B000000, 0x0F800000, 0x0F900000, 0x08000200
SYSMS, BEATCNT, BEATTAB = 0x0B704A80, 0x0BA3C05C, 0x0BA3C060
bad = 0


def chk(what, ok):
    global bad
    bad += not ok
    if not ok or not what.startswith(" "):
        print(("ok   " if ok else "FAIL ") + what.strip(), flush=True)


class Box:
    def __init__(self, elf, at):
        self.m, sh = Mem(), "work/sh-tools/bin/sh-elf-"
        b = f"{elf}.hide{os.getpid()}.bin"
        subprocess.run([sh + "objcopy", "-O", "binary", "-j", ".entry", "-j", ".text", "-j", ".rodata",
                        "-j", ".data", elf, b], check=True)
        self.m.put(at, open(b, "rb").read())
        os.remove(b)
        self.sy = {x.split()[2].lstrip("_"): int(x.split()[0], 16) for x in
                   subprocess.check_output([sh + "nm", elf], text=True).splitlines() if len(x.split()) == 3}
        self.m.w16(STUB, 0x000B); self.m.w16(STUB + 2, 0xE001)             # rts; mov #1,r0

    def call(self, name, *a, stack=()):
        c = SH4(self.m)
        c.sr = MD | BL | 0xF0
        c.b0, c.b1, c.rhi = [0] * 8, [0] * 8, [0] * 8
        c.rhi[7], c.pr, c.pc = STACK, MAGIC, self.sy[name] if isinstance(name, str) else name
        for i, v in enumerate(a):
            c.b0[4 + i] = c.b1[4 + i] = v & 0xFFFFFFFF

        def tr(pc, op):
            if pc == MAGIC:
                from emu.sh4 import PcHalt
                raise PcHalt(pc)
        c.trace = tr
        r = c.run(limit=30_000_000)
        assert (c.pc & 0x1FFFFFFF) == MAGIC, (name, r, hex(c.pc))
        return c.b0[0], c.b1[0]

    def set(self, name, v):
        self.m.w32(self.sy[name], v)

    def layer(self, px=None, stride=800):
        if px is not None:
            self.m.put(LAY, px.astype("<u2").tobytes())
            return None
        out = b"".join(bytes(self.m._p(LAY + 65536 * i)[0]) for i in range((stride * 960 >> 16) + 1))
        return np.frombuffer(out[:stride * 960], "<u2").reshape(480, stride).copy()


def rgb565(img):
    a = np.asarray(img.convert("RGB")).astype(np.uint16)
    return (a[..., 0] >> 3) << 11 | (a[..., 1] >> 2) << 5 | a[..., 2] >> 3


def png(px, path):
    a = np.stack([(px >> 11) << 3, (px >> 5 & 63) << 2, (px & 31) << 3], -1).astype(np.uint8)
    Image.fromarray(a).save(path)


def beats(m):
    m.w32(SYSMS, 60_000)
    m.w32(BEATCNT, 400)
    for i in range(400):
        m.w32(BEATTAB + 8 * i, 469 * i); m.w32(BEATTAB + 8 * i + 4, i % 4 + 1)


def look(view, out):
    import compile as C
    import cdjview
    import viewstyles as VS
    base, day = C.day_of(view)
    for perf in (False, True):
        grab = []                                      # the recorded parts, for the boxes
        real = C.build
        C.build = lambda img, p, *a, **k: (grab.append(p.rec), real(img, p, *a, **k))[1]
        try:
            with C.day_on(day):
                blob, img = (cdjview.compile_view(base, perf) if base in ("3000", "1500x")
                             else VS.compile_view(base, perf))
        finally:
            C.build = real
        b = Box("build/viewengine/ve.elf", 0x09A00000)
        m = b.m
        m.put(BLOB, blob)
        back = rgb565(img)
        b.layer(back)
        b.set("cb", BLOB); b.set("L", LAY); b.set("S", 800)
        m.w32(0x0BA371D4, 7 if perf else 1)
        beats(m)
        m.w16(0x09D24692, 12800)
        nf, fo = struct.unpack_from("<II", blob, 16)
        assert nf <= 64
        for i, v in enumerate((180_000, 300_000, 120_000, 120_000, 0)):
            m.w32(NOW + 4 * i, v)
        mt = b.sy["mt"]                                 # linked deck: 128.0, on the beat
        b.set("pm_peer", 2)
        for i in range(64):
            m.w32(0x09A3C600 + 4 * i, 0xFFFFFFFF)
        st = 0x0A8D0150 + 2 * 0x11C
        m.w16(st + 0x90, 12800); m.w16(st + 0x92, 0x8000); m.w32(st + 0x8C, 0x100000)
        seed_link(b, mt)

        def run(hide, fresh=True):
            if fresh:                                  # a change of the setting = the whole layer again (ve_flush)
                b.layer(back)
                for i in range(64):
                    m.w32(0x09A3C600 + 4 * i, 0xFFFFFFFF)
            m.w8(MS.MSHIDE, hide)
            b.call("fields_update", 0, BLOB + fo, nf, NOW)
            return b.layer()
        show = run(0)
        hid = run(1)
        again = run(1, False)
        rec = grab[-1]
        zone = np.zeros((480, 800), bool)
        nums = [r for r in rec if r["kind"] == "text" and r["segs"][0][0] in ("bpm", "bpm2", "peerbpm")]
        rul = [r for r in rec if r["kind"] == "ruler"]
        dots = [r for r in rec if r["kind"] == "dots"]
        pat = [r for r in rec if r["kind"] == "patch"]
        for r in nums + rul + pat:
            x0, y0, x1, y1 = r["box"]
            zone[y0:y1, x0:x1] = True
        for r in dots:
            hh = r.get("hh", r["r"])
            zone[r["y"] - hh - 1:r["y"] + hh + 2, r["x"] - r["r"] - 1:r["x"] + 3 * r["step"] + r["r"] + 2] = True
        want = np.where(zone, back, show)
        for r in pat:
            x0, y0, x1, y1 = r["box"]
            want[y0:y1, x0:x1] = hid[y0, x0]
            c = np.unique(back[y0 - 1:y1 + 1, x0 - 2:x1 + 2][:, 0])
            chk(f" {view} {perf}: patch {r['box']} in the colour around it", hid[y0, x0] in c)
        # a big digit / the last tick can stand a pixel or two outside its box
        near = np.pad(zone, 2)
        near = np.any([near[2 + dy:482 + dy, 2 + dx:802 + dx] for dy in range(-2, 3) for dx in range(-2, 3)], axis=0)
        want = np.where(near & ~zone & (hid == back), back, want)
        nm = f"{view} {'PERFORM' if perf else 'player'}"
        chk(f" {nm}: has a BPM", bool(nums))
        seen = all((show[r["box"][1]:r["box"][3], r["box"][0]:r["box"][2]] !=
                    back[r["box"][1]:r["box"][3], r["box"][0]:r["box"][2]]).any() for r in nums + rul)
        chk(f" {nm}: SHOW draws every one of them", seen)
        chk(f"{nm}: HIDE takes away the BPM and the meters, nothing else",
            (hid == want).all() and (hid != show).any())
        if (hid != want).any():
            ys, xs = np.where(hid != want)
            print("     differs at", xs.min(), ys.min(), xs.max(), ys.max())
        chk(f" {nm}: stays hidden", (again == hid).all())
        if out:
            png(show, f"{out}/{view}_{'perform' if perf else 'main'}_show.png")
            png(hid, f"{out}/{view}_{'perform' if perf else 'main'}_hide.png")
        run(0)
        chk(f"{nm}: SHOW brings the same picture back", (b.layer() == show).all())


def seed_link(b, mt):
    """the beat tracker as after a few beats of the other deck (mtap.h struct mtap)"""
    import re
    src = open("tools/phasemeter/mtap.h").read()
    body = re.search(r"struct mtap \{(.*?)\}|typedef struct[^{]*\{(.*?)\} mtap", src, re.S)
    body = re.sub(r"/\*.*?\*/", "", body.group(1) or body.group(2), flags=re.S)
    names = [n.strip() for ln in body.split(";") if ln.strip() for n in ln.strip().split(None, 1)[1].split(",")]
    b.set("m_sel", 0)
    for i, n in enumerate(names):
        v = {"p": 469, "a": 59_800, "bar": 2, "t": 59_800}.get(n, 0)
        b.m.w32(mt + 4 * i, v)


def classic(out):
    for mode, dy in ((1, 0), (7, -103)):
        for typ in (0, 1):
            b = Box("build/phasemeter/pm.elf", 0x09798000)
            m = b.m
            beats(m)
            m.w32(0xA0000000 | 0x0C0E6D18, 9000)
            nm = f"deck's own {'player' if mode == 1 else 'PERFORM'} screen, TYPE {2 - typ}"
            px = np.zeros((480, 800), np.uint16)
            px[20:64, 652:784] = 0x4208                # PERFORM button: a screen is up
            px[380:470, 690:790] = 0x0841              # the BPM cell, another background than black
            px[407:432, 705:780:3] = 0xFFFF            # its digits
            px[445:455, 730:760] = 0x8410              # the word under them stays
            px[117 + dy:158 + dy, 258:474] = 0x89E0    # the stock meter
            b.layer(px)
            m.w32(0x0BA371D4, mode)
            m.w8(b.sy["pm_mode"], typ)
            lst, req = 0x0A800000, 0x0A810000
            # the full-screen compose request, as pm_hook knows it
            for i, v in ((13, 0x4C), (14, LAY), (16, 0x58), (17, 800), (27, 0x82000000), (29, 0x032001E0)):
                m.w32(lst + 4 * i, v)
            m.w32(req, lst); m.w32(req - 4, lst + 4 * 40); m.w32(req + 12, LAY); m.w32(req + 32, 1600)
            if typ == 0:
                b.call("pm_hook", 0, req)
                chk(f" {nm}: SHOW leaves the deck's screen alone", (b.layer() == px).all())
            m.w8(MS.MSHIDE, 1)
            b.call("pm_hook", 0, req)
            got = b.layer()
            want = px.copy()
            want[116 + dy:159 + dy, 258:474] = 0
            want[116 + dy:146 + dy, 164:258] = 0
            want[403:435, 700:781] = 0x0841
            chk(f"{nm}: HIDE takes away the BPM digits and the meter, nothing else", (got == want).all())
            # the deck repaints a digit / a box: taken out of its list; other things pass

            def quad(x0, y0, x1, y1):
                p, w = 0xA0820000, [0x82000000, 0, 0, 0, x0 << 16 | y0, x1 << 16 | y0, x1 << 16 | y1, x0 << 16 | y1]
                for i, v in enumerate(w):
                    m.w32(p + 4 * i, v)
                m.w32(0x0A830000, p); m.w32(0x0A830000 - 4, p + 32)
                m.w32(0x0A830000 + 12, LAY); m.w32(0x0A830000 + 32, 1600)
                b.call("pm_hook", 0, 0x0A830000)
                return all(m.r32(p + 4 * i) == 0x08000000 for i in range(8))
            m.w8(b.sy["pm_mode"], typ)
            chk(f" {nm}: a repainted BPM digit is dropped", quad(720, 406, 740, 432))
            chk(f" {nm}: a repainted meter row is dropped", quad(258, 117 + dy, 474, 137 + dy))
            chk(f" {nm}: the tempo passes", not quad(560, 406, 640, 432))
            m.w8(MS.MSHIDE, 0)
            chk(f" {nm}: SHOW: a BPM digit passes", not quad(720, 406, 740, 432))
            m.w8(MS.MSHIDE, 1); m.w8(0x081DBDF1, 1)
            b.layer(px)
            b.call("pm_hook", 0, req)
            chk(f" {nm}: MODS OFF = the deck's own screen", (b.layer() == px).all())


def utility():
    import utility as U
    b = Box("build/utility/ut.elf", 0x09794000)
    m, n = b.m, U.STOCK_N + U.NOURS
    recs = [b.sy["ut_tab"] + U.REC * i for i in range(U.STOCK_N, n)]
    text = lambda a: "".join(iter(lambda i=iter(range(99)): chr(m.r16(a + 2 * next(i))), "\0"))
    names = [text(m.r32(r)) for r in recs]
    chk(f"UTILITY has the row ({len(names)} mod rows)", names.count("BPM + PHASE METER") == 1 and len(names) == 18)
    chk(" the last rows keep their places", names[-2:] == ["QUANTIZE BEAT VALUE", "THEME"])
    r = recs[names.index("BPM + PHASE METER")]
    m.w16(0x08DD0C6E, 0x000B); m.w16(0x08DD0C70, 0xE001)     # the deck's draw routine: just returns
    b.call("ut_draw", r, 0)
    chk(" nothing that can hide them installed", text(m.r32(m.r32(r + 4))) == "NOT INSTALLED")
    pm = {x.split()[2].lstrip("_"): int(x.split()[0], 16) for x in open("build/phasemeter/pm.syms")}
    m.w32(pm["pm_prev"], 0x08E7D278)
    seen = []
    for v in (1, 0):
        b.call("ut_draw", r, 0)
        m.w32(r + 16, v)
        b.call("ut_commit", r)
        m.w32(r + 16, 0xFFFFFFFF)
        b.call("ut_draw", r, 0)
        seen.append((m.r8(MS.MSHIDE), text(m.r32(m.r32(r + 4) + 4 * m.r32(r + 12)))))
    chk(f"choosing it switches it: {seen}", seen == [(1, "HIDE"), (0, "SHOW")])


def main():
    a = sys.argv[1:]
    out = None
    if "--png" in a:
        i = a.index("--png")
        out = a[i + 1]
        os.makedirs(out, exist_ok=True)
        del a[i:i + 2]
    if not a or "classic" in a:
        utility()
        classic(out)
    for v in [x for x in a if x != "classic"] or ["3000", "1500x", "club", "minimal", "retro", "studio", "big-wave", "club+day"]:
        look(v, out)
    print("RESULT:", "PASS" if not bad else f"{bad} FAILED")
    return bad != 0


if __name__ == "__main__":
    sys.exit(main())
