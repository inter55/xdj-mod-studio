#!/usr/bin/env python3
"""settings_kept_test.py -- the mod settings of the last session come back
after power-off (tools/utility/ut.c sv_tick).

Runs the REAL compiled ut.elf on a bare SH-4 -- no firmware, no deck. The
deck's own routines it calls are played by us: the filter condition setter
0x08B34D5A, the file open / read / seek / close, the theme switch. The stick
is a dict that outlives the power cycles.
Run: .venv/bin/python tools/settings_kept_test.py"""
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path[:0] = [".", "tools", "tools/viewengine"]
import mysettings as MS, rgb_overview as RO, theme_switch as TS       # noqa: E402,E401
import hide_beats_test as H                                           # noqa: E402
from viewengine_wavematch_test import SH4, MAGIC, MD, BL              # noqa: E402
from emu.sh4 import PcHalt                                            # noqa: E402

SYSMS, MNT, OWN, REC = 0x0B704A80, 0x0A8BE6A8, 0x0A8BE5E8, 0x0A8D0150
SETCOND, OPEN, CLOSE, READ, SEEK, SLEEP = 0x08B34D5A, 0x08DDF53C, 0x08DDF992, 0x08C61A6C, 0x08C62E1C, 0x08E0335C
ST, VALS, VE, TSAPPLY = 0x09603674, 0x09604000, 0x09A00000, 0x0977F000
STAGE, HANDLE = 0x09A50000, 0x0A700000
chk = H.chk
H_LOOK = 7
for _c in b"club":
    H_LOOK = (H_LOOK * 31 + _c) & 0xFFFFFFFF
H_LOOK = H_LOOK % 254 + 1


def looks():
    """a LOOKS.BIN with two (empty) looks"""
    s5 = lambda b: __import__("functools").reduce(lambda s, c: (s * 33 + c) & 0xFFFFFFFF, b, 5381)     # noqa: E731
    head, body = b"", b""
    for i, n in enumerate((b"club", b"retro")):
        z = b"".join(struct.pack("<6I", 0x09A40000 + 32 * k, 32, 0x09A10000 + 0x1000 * k, 64, 64, 1) for k in range(4))
        p = bytes([i + 1]) * 128
        head += struct.pack("<16s4I", n, 16 + 64 + len(body), len(z + p), s5(z) ^ s5(p), 0)
        body += z + p
    return struct.pack("<4I", 0x4C4A4458, 1, 2, 0) + head + body


class Deck(H.Box):
    """one power cycle: a deck with the mods on and `stick` in it"""
    def __init__(self, stick, own=0, takes=True, look=b"club", stars=True):
        super().__init__("build/utility/ut.elf", 0x09794000)
        self.stick, self.takes, self.writes, self.fpos, self.at = stick, takes, 0, 0, 0
        m = self.m
        self.pm = {x.split()[2].lstrip("_"): int(x.split()[0], 16) for x in open("build/phasemeter/pm.syms")}
        self.tw = {x.split()[2].lstrip("_"): int(x.split()[0], 16) for x in open("build/tweaks/tw.syms")}
        m.w32(self.pm["pm_prev"], 1); m.w32(self.pm["pm_mode"], 1); m.w32(self.tw["tw_head"], 0x4B455754)
        m.w8(RO.MODE_ADDR, 1)                              # what the mods file starts with: RGB, TYPE 1
        for i, v in enumerate((0x57535458, 0, 0, 5, 0, 0, 0, 0x100)):
            m.w32(TS.TS_DATA + 4 * i, v)
        m.w32(TS.TS_BASE, 1); m.w32(TS.TS_BASE + 4, TSAPPLY)
        self.on, self.cam, self.name = VE + 0x100, VE + 0x104, VE + 0x110
        for a, v in ((0, 0x31304556), (20, self.on), (28, VE + 0x140), (32, VE + 0x108), (36, self.name), (40, self.cam)):
            m.w32(VE + a, v)
        m.put(self.name, look.ljust(16, b"\0")); m.w32(self.on, 1)
        m.w32(OWN, own)
        for a in (SETCOND, OPEN, CLOSE, READ, SEEK, SLEEP, TSAPPLY):
            m.w16(a, 0x000B); m.w16(a + 2, 0x0009)
        m.w32(SYSMS, 20_000)
        self.mounted = False

    def ours(self):
        return self.stick["rating"][1] if self.stick.get("rating") else 0

    def store(self):                                       # the deck's condition store, from the stick's file
        r = self.stick.get("rating")
        if r is not None:
            self.m.w32(ST + 8 + 56 + 4, r[2]); self.m.w16(ST + 8 + 56 + 0xE, 2); self.m.w32(ST + 8 + 56 + 0x10, VALS)
            self.m.w32(VALS, r[0]); self.m.w32(VALS + 4, r[1])

    def call(self, name, *a):
        m = self.m
        c = SH4(m)
        c.sr = MD | BL | 0xF0
        c.b0, c.b1, c.rhi = [0] * 8, [0] * 8, [0] * 8
        c.rhi[7], c.pr, c.pc = H.STACK, MAGIC, self.sy[name]
        for i, v in enumerate(a):
            c.b0[4 + i] = c.b1[4 + i] = v

        def tr(pc, op):
            p = pc & 0x1FFFFFFF
            g = lambda i: c.gr(i)                          # noqa: E731
            if pc == MAGIC:
                raise PcHalt(pc)
            if p == SETCOND:
                assert (g(4), g(5), g(6), g(7)) == (0x300, 7, 0, 12), "setter arguments"
                b = m.r32(g(15)) & 0x1FFFFFFF
                assert m.r16(b + 2) == 2 and m.r8(b + 1) == 0, "RATING keeps its two numbers and 'equals'"
                self.writes += 1
                if self.takes:
                    self.stick["rating"] = [m.r32(b + 4), m.r32(b + 8), m.r8(b) & 1]
                    self.store()
            elif p == OPEN:
                self.fpos = 0
                m.w32(HANDLE, HANDLE + 64); m.w8(HANDLE + 64 + 17, 0); m.w16(0x0C8D8028 + 0x20 * 12, 3)
                c.set_gr(0, HANDLE if "looks" in self.stick else 0)
            elif p == READ:
                d = self.stick["looks"][self.fpos:self.fpos + g(6)]
                m.put(g(4), d); self.fpos += len(d); c.set_gr(0, len(d))
            elif p == SEEK:
                self.fpos = g(5); c.set_gr(0, 0)
            elif p == SLEEP:
                m.w32(SYSMS, m.r32(SYSMS) + 5)
            elif p == TSAPPLY:
                m.w8(TS.TS_DATA + 32, m.r8(TS.TS_DATA + 33))
        c.trace = tr
        r = c.run(limit=30_000_000)
        assert (c.pc & 0x1FFFFFFF) == MAGIC, (name, r, hex(c.pc))
        return c.gr(0)

    def run(self, sec):
        for _ in range(int(sec * 5)):                      # 5 looks at the settings a second
            t = self.m.r32(SYSMS) + 200
            self.m.w32(SYSMS, t)
            self.at += 1
            if self.at == 20 and self.stick.get("in", True):      # 4 s: stick mounted, its filter file read 1 s later
                self.m.w32(MNT + 3 * 0xA4 + 8, 2); self.m.w8(MNT + 3 * 0xA4 + 4, 0x43)
            if self.at == 25 and self.stick.get("in", True):
                self.store()
            for _ in range(4):
                self.call("ls_tick")
            if self.m.r32(self.on) & 2:                     # the engine has unpacked the look
                self.m.w32(self.on, 1)

    def get(self):
        m = self.m
        nm = bytes(m.r8(self.name + i) for i in range(16)).split(b"\0")[0].decode()
        return dict(wave=m.r8(RO.MODE_ADDR), brake=m.r8(MS.MSBRAKE), gate=m.r8(MS.MSGATE), cues=m.r8(MS.MSHCCOL),
                    vinyl=m.r8(MS.MSHIDE), phase=m.r32(self.pm["pm_mode"]), qbv=m.r32(self.tw["tw_qv"]),
                    camelot=m.r32(self.cam), theme=m.r8(TS.TS_DATA + 32), own=m.r32(self.sy["ls_own"]),
                    look=nm if m.r32(self.on) else "classic")

    def set(self, **k):
        m = self.m
        for n, v in k.items():
            if n in ("phase", "qbv", "camelot", "own"):
                m.w32({"phase": self.pm["pm_mode"], "qbv": self.tw["tw_qv"], "camelot": self.cam, "own": self.sy["ls_own"]}[n], v)
            elif n == "look":
                m.w32(self.on, int(v != "classic"))
                if v != "classic": m.put(self.name, v.encode().ljust(16, b"\0"))
            else:
                m.w8({"wave": RO.MODE_ADDR, "brake": MS.MSBRAKE, "gate": MS.MSGATE, "cues": MS.MSHCCOL,
                      "vinyl": MS.MSHIDE, "theme": TS.TS_DATA + 32, "off": MS.MSOFF}[n], v)


def main():
    stick = {"rating": [4, 0, 1], "looks": looks()}         # the DJ's own filter: 4 stars, ticked
    d = Deck(stick)
    first = d.get()
    d.run(20)
    chk("a new stick, nothing changed: nothing written", d.writes == 0 and d.get() == first)
    mine = dict(wave=2, brake=3, gate=1, cues=2, vinyl=1, phase=0, qbv=2, camelot=1, theme=4, own=1, look="retro")
    d.set(**mine)
    d.run(1); chk("not while you are still choosing", d.writes == 0)
    d.run(6); chk(f"saved once a few seconds after the last change ({d.writes})", d.writes == 1)
    chk("the DJ's own filter is untouched", stick["rating"][0] == 4 and stick["rating"][2] == 1)
    d.run(10); chk("and not again", d.writes == 1)

    d = Deck(stick)                                         # ---- power off, power on
    chk("power on: the mods file's settings", d.get() == first)
    d.run(25)
    chk(f"every setting is back: {d.get()}", d.get() == mine)
    chk("bringing them back writes nothing", d.writes == 0)
    d.set(vinyl=0, look="classic"); d.run(6)
    d = Deck(stick); d.run(25)
    chk("next session: vinyl mode off and the classic screen are kept too", d.get() == dict(mine, vinyl=0, look="classic"))

    stick["rating"][:] = [2, 0, 0]; d.store(); d.run(6)     # the filter screen writes {stars, 0}
    chk("stars changed in the track filter: ours is put back, the stars stay",
        d.ours() and stick["rating"][0] == 2 and d.writes == 1)
    d.set(off=1, wave=0); d.run(8)
    chk("MODS OFF is not kept", d.writes == 1)

    s2 = {"rating": [3, d.ours() ^ 0x10, 0], "looks": looks()}
    d = Deck(s2); d.run(25)
    chk("a damaged value is ignored", d.get() == first and d.writes == 0)
    d = Deck({"looks": looks()}); d.run(18); d.set(vinyl=1); d.run(6)
    chk("a stick without a filter file: saved, 3 stars unticked", d.writes == 1 and d.stick["rating"][0::2] == [3, 0])
    d = Deck({"looks": looks()}, takes=False); d.run(18); d.set(vinyl=1); d.run(6)
    for v in (0, 1): d.set(vinyl=v); d.run(5)
    chk(f"a deck that does not take it: tried once, then left alone ({d.writes})", d.writes == 1)
    d = Deck({"in": False}); d.run(18); d.set(vinyl=1); d.run(20)
    chk("no stick: nothing written", d.writes == 0)
    s3 = {"rating": list(stick["rating"])}                  # LOOKS.BIN gone
    s3["rating"][1] = 0
    a = Deck(s3); a.run(18); a.set(look="retro", wave=2); a.run(6)
    d = Deck(s3); d.run(60)
    chk("the look is not on the stick: the rest is back, the old look stays", d.get() == dict(first, wave=2))
    # ---- linked: this deck is switched on while the other one (player 1) plays with other settings
    for own, late in ((1, 0), (0, 0), (0, 1)):
        st = {"rating": [3, 0, 0], "looks": looks()}
        a = Deck(st); a.run(18); a.set(wave=2, brake=3, vinyl=1, own=own); a.run(6)
        d = Deck(st, own=2)
        if late: d.run(12)
        for i, ch in enumerate(b"XDJ-700\0"): d.m.w8(REC + 0x11C + 0x0B + i, ch)
        other = 1 << 13 | 1 << 15 | 1 << 16 | H_LOOK        # RGB, TYPE 1, 2X, club; changed 5 times
        d.m.w32(REC + 0x11C + 0x118, other | (other ^ other >> 6 ^ other >> 12 ^ other >> 18 ^ other >> 24 ^ 0x2A) << 26 & 0xFFFFFFFF)
        d.m.w32(REC + 0x11C + 0x114, 0x584D0005)
        d.run(30); g = d.get()
        seq = d.m.r32(REC + 2 * 0x11C + 0x114)
        if own:
            chk("linked, OWN SETTINGS: this deck's own come back", (g["wave"], g["brake"], g["vinyl"]) == (2, 3, 1) and seq == 0)
        else:
            chk("linked, SAME SETTINGS: the running deck wins; vinyl mode is this deck's own" + " (linked later)" * late,
                (g["wave"], g["brake"], g["vinyl"]) == (1, 1, 1) and seq == 0x584D0005)
    print("RESULT:", "PASS" if not H.bad else f"{H.bad} FAILED")
    return H.bad != 0


if __name__ == "__main__":
    sys.exit(main())
