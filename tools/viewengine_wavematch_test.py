#!/usr/bin/env python3
"""viewengine_wavematch_test.py -- do both waveforms of a look show the track
that plays? (report on 2.1.1: waveforms not matching the audio, the big one
not matching the overview at the bottom)

Runs the REAL compiled track_update() of the view engine (ve.elf) on a bare
SH-4 with made-up tracks -- no firmware, no deck. The deck fills its analysis
cache in steps (overview first, colour sections later), so each case changes
the cache between screens the way a track change does.

Needs the SH compiler (tools/build_sh_gcc.sh): sh tools/viewengine/build.sh
Run: .venv/bin/python tools/viewengine_wavematch_test.py [path/to/ve.elf]
"""
import os
import random
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path[:0] = [".", "tools"]
from emu.sh4 import SH4, PcHalt, MD, BL            # noqa: E402
import rgb_detail as RD                            # noqa: E402
import rgb_overview as RO                          # noqa: E402

MAGIC, STACK = 0x08000118, 0x0F800000
PREVIEW, LEN150, CTX_TAB, CTX = 0x0BA3BCCC, 0x0BA3C050, 0x09826BE4, 0x0A000000
IDX, PWAV = CTX + 0x13B8, CTX + 0xD9C
VE_S7, VE_S6 = 0x09B80000, 0x09BC0000


class Mem:
    """sparse RAM; P1/P2/P3 aliases are the same bytes"""
    tick = None

    def __init__(self):
        self.pg = {}

    def _p(self, a):
        a &= 0x1FFFFFFF
        k = a >> 16
        if k not in self.pg:
            self.pg[k] = bytearray(0x10000)
        return self.pg[k], a & 0xFFFF

    def r8(self, a):
        p, o = self._p(a)
        return p[o]

    def r16(self, a):
        p, o = self._p(a)
        return p[o] | p[o + 1] << 8

    def r32(self, a):
        p, o = self._p(a)
        return int.from_bytes(p[o:o + 4], "little")

    def w8(self, a, v):
        p, o = self._p(a)
        p[o] = v & 255

    def w16(self, a, v):
        p, o = self._p(a)
        p[o:o + 2] = (v & 0xFFFF).to_bytes(2, "little")

    def w32(self, a, v):
        p, o = self._p(a)
        p[o:o + 4] = (v & 0xFFFFFFFF).to_bytes(4, "little")

    def put(self, a, b):
        for i, v in enumerate(b):
            self.w8(a + i, v)

    def get(self, a, n):
        return bytes(self.r8(a + i) for i in range(n))

    def take_interrupt(self, imask):
        return None


class Track:
    def __init__(self, seed, n, at):
        r = random.Random(seed)
        sec = lambda t, e, cnt: (t + struct.pack(">IIIII", 24, 24 + e * cnt, e, cnt, 0x960000) +
                                 bytes(r.randrange(256) for _ in range(e * cnt)))
        self.n = n
        self.pwav = bytes(r.randrange(1, 20) | r.randrange(8) << 5 for _ in range(400))
        self.s = {b"PWV7": sec(b"PWV7", 3, n), b"PWV5": sec(b"PWV5", 2, n),
                  b"PWV6": sec(b"PWV6", 3, 1200), b"PWV4": sec(b"PWV4", 6, 1200)}
        self.at = {t: at + 0x10000 * i for i, t in enumerate(self.s)}


class Deck:
    def __init__(self, elf):
        sh = "work/sh-tools/bin/sh-elf-"
        self.m = Mem()
        b = elf + ".wavematch.bin"
        subprocess.run([sh + "objcopy", "-O", "binary", "-j", ".entry", "-j", ".text", "-j", ".rodata",
                        "-j", ".data", elf, b], check=True)
        self.m.put(0x09A00000, open(b, "rb").read())
        os.remove(b)
        if b" .c2" in subprocess.check_output([sh + "objdump", "-h", elf]):        # the second code piece (2026-12-28)
            subprocess.run([sh + "objcopy", "-O", "binary", "-j", ".c2", elf, b], check=True)
            self.m.put(0x099F8000, open(b, "rb").read())
            os.remove(b)
        self.sy = {x.split()[2].lstrip("_"): int(x.split()[0], 16) for x in
                   subprocess.check_output([sh + "nm", elf], text=True).splitlines() if len(x.split()) == 3}
        self.m.w32(CTX_TAB, CTX)

    def player(self, t):                     # what the player holds: length + overview
        self.m.w32(LEN150, t.n)
        self.m.put(PREVIEW, b"".join(bytes((v & 31, v >> 5)) for v in t.pwav))

    def dat(self, t):                        # the cache's overview (.DAT)
        self.m.put(PWAV, struct.pack("<IIII", RO.TAG_PWAV, 20, 420, 400) + bytes(4) + t.pwav)

    def ext(self, *secs):                    # the cache's colour sections (.EXT): (track, tag) ...
        self.m.w32(IDX, len(secs))
        for i, (t, tag) in enumerate(secs):
            self.m.put(t.at[tag], t.s[tag])
            for o, v in ((0, 0), (4, struct.unpack("<I", tag)[0]), (8, len(t.s[tag])), (12, t.at[tag])):
                self.m.w32(IDX + 4 + 16 * i + o, v)

    def screens(self, n):
        for _ in range(n):
            c = SH4(self.m)
            c.sr = MD | BL | 0xF0
            c.b0, c.b1, c.rhi = [0] * 8, [0] * 8, [0] * 8
            c.rhi[7], c.pr, c.pc = STACK, MAGIC, self.sy["track_update"]

            def tr(pc, op):
                if pc == MAGIC:
                    raise PcHalt(pc)
            c.trace = tr
            res = c.run(limit=5_000_000)
            if (c.pc & 0x1FFFFFFF) != MAGIC:
                raise SystemExit(f"track_update did not return: {res} pc {c.pc:#x}")

    def v(self, name):
        return self.m.r32(self.sy[name])

    def holds(self, a, t, tag):
        return self.m.get(a, len(t.s[tag])) == t.s[tag]


ALL = (b"PWV5", b"PWV4", b"PWV7", b"PWV6")


def main():
    elf = sys.argv[1] if len(sys.argv) > 1 else "build/viewengine/ve.elf"
    a, b = Track(1, 900, 0x0A100000), Track(2, 1400, 0x0A200000)
    twin = Track(3, 1000, 0x0A300000)        # as long as `a`, within the 1 s of the length check
    bad = 0

    def chk(what, ok):
        nonlocal bad
        bad += not ok
        print(("ok   " if ok else "FAIL ") + what)

    def shows(d, t):
        return (d.v("ve_src7") == 7 and d.v("ve_src6") == 6 and
                d.holds(VE_S7, t, b"PWV7") and d.holds(VE_S6, t, b"PWV6"))

    def loaded(t):
        d = Deck(elf)
        d.player(t); d.dat(t); d.ext(*((t, x) for x in ALL)); d.screens(20)
        return d

    d = loaded(a)
    chk("a track shows its own two waveforms", shows(d, a))
    d.player(b); d.dat(b); d.screens(6)      # overview is the new track's, colours still the old one's
    chk("old colour data is not shown for the new track", not d.v("ve_ok7") and not d.v("ve_ok6"))
    d.ext(*((b, x) for x in ALL)); d.screens(40)
    chk("... and the new track's appear once they are read", shows(d, b))

    ver = d.v("ve_trk_ver")
    d.dat(a); d.ext(*((a, x) for x in ALL)); d.screens(40)
    chk("browsing another track changes nothing", shows(d, b) and d.v("ve_trk_ver") == ver)
    d.dat(b); d.ext(*((b, x) for x in ALL)); d.screens(40)
    chk("back again: no needless redraw", shows(d, b) and d.v("ve_trk_ver") == ver)

    d = loaded(a)
    d.player(b); d.dat(b); d.ext((b, b"PWV5"), (b, b"PWV4"), (b, b"PWV7"), (a, b"PWV6")); d.screens(6)
    d.ext(*((b, x) for x in ALL)); d.screens(40)
    chk("sections read one by one: big waveform and overview end up the same track", shows(d, b))

    d = loaded(a)                            # RGB / BLUE draw from the private copies
    d.player(twin); d.dat(twin); d.ext(*((twin, x) for x in ALL)); d.screens(40)
    chk("RGB: a track as long as the last one replaces it",
        d.holds(RO.SLOT5, twin, b"PWV5") and d.holds(RO.SLOT4, twin, b"PWV4"))
    d = loaded(a)
    d.player(b); d.dat(b); d.ext((b, b"PWV5"), (b, b"PWV6")); d.screens(40)
    chk("RGB: never the new big waveform over the last overview",
        not (d.holds(RO.SLOT5, b, b"PWV5") and d.m.r32(RO.SLOT4) == RD.TAG_PWV4 and d.holds(RO.SLOT4, a, b"PWV4")))
    d = Deck(elf)                            # over LINK: from the fetched slots, no cache
    d.player(b)
    d.m.put(RO.SLOT5, b.s[b"PWV5"]); d.m.put(RO.SLOT4, b.s[b"PWV4"]); d.screens(20)
    chk("LINK: RGB sections first", d.v("ve_src7") == 5 and d.v("ve_src6") == 4)
    d.m.put(RO.SLOT6, b.s[b"PWV6"]); d.m.put(RD.SLOT7, b.s[b"PWV7"]); d.screens(40)
    chk("LINK: 3-band when it has arrived", shows(d, b))
    print("RESULT:", "PASS" if not bad else f"{bad} FAILED")
    return bad != 0


if __name__ == "__main__":
    sys.exit(main())
