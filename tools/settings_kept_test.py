#!/usr/bin/env python3
"""settings_kept_test.py -- the mod settings of the last session come back
at power-on, from the deck's own stick or else from a linked deck's; after
that every deck is on its own (tools/utility/ut.c ls_tick).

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
import mysettings as MS, rgb_overview as RO, theme_switch as TS, utility as U       # noqa: E402,E401
import hide_beats_test as H                                           # noqa: E402
from viewengine_wavematch_test import SH4, MAGIC, MD, BL              # noqa: E402
from emu.sh4 import PcHalt                                            # noqa: E402

SYSMS, MNT, OWN, REC = 0x0B704A80, 0x0A8BE6A8, 0x0A8BE5E8, 0x0A8D0150
SETCOND, OPEN, CLOSE, READ, SEEK, SLEEP = 0x08B34D5A, 0x08DDF53C, 0x08DDF992, 0x08C61A6C, 0x08C62E1C, 0x08E0335C
ST, VALS, VE, TSAPPLY = 0x09603674, 0x09604000, 0x09A00000, 0x0977F000
STAGE, HANDLE = 0x09A50000, 0x0A700000
COUNT, MODEW, EDIT, SHOW = 0x0E736750, 0x0BA371D4, 0x0BA37250, 0x08DD2212     # the UTILITY list
chk = H.chk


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
        self.stick, self.takes, self.writes, self.fpos, self.at, self.read = stick, takes, 0, 0, 0, -1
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
        for a in (SETCOND, OPEN, CLOSE, READ, SEEK, SLEEP, TSAPPLY, SHOW):
            m.w16(a, 0x000B); m.w16(a + 2, 0x0009)
        m.w32(SYSMS, 20_000)
        m.w32(COUNT, 16 + U.NOURS); self.shown, self.seen, self.hist = [], set(), []

    def insert(self, stick):
        self.stick, self.read = stick, self.at + 5
        self.m.w32(MNT + 3 * 0xA4 + 8, 2); self.m.w8(MNT + 3 * 0xA4 + 4, 0x43)

    def play(self):
        self.m.w32(0x0BA3C050, 300_000)

    def ours(self):
        return self.stick["rating"][1] if self.stick.get("rating") else 0

    def filter_file(self):                                 # as the deck writes it (1.15 in the emulator, 2026-12-23)
        r = self.stick.get("rating")
        if r is None or not self.stick.get("file", True): return None
        c = lambda n, head, *v: struct.pack(f">4s4I{len(v)}I", b"FCND", 20, 20 + 4 * len(v), n, head, *v)      # noqa: E731
        b = c(6, 0x00060002, 12220, 13780) + c(12, 0x00110004, 16, 15, 14, 18) + c(7, 2 | r[2] << 24, r[0], r[1]) + c(15, 0x00110001, 0)
        return struct.pack(">4s3I", b"FMAI", 0x74, 0x74 + len(b), 0).ljust(0x70, b" ") + struct.pack(">I", 4) + b

    def store(self):                                       # the deck's condition store, from the stick's file
        # as the firmware leaves it (2026-12-23, emulator): with a library on the stick every condition is set up, with
        # or without a filter file; without one the store stays all 0
        self.m.w32(ST + 8 + 56 + 0x18, 0x08B36138 if self.stick.get("library", True) else 0)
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
                self.fpos, path, q = 0, "", g(4)
                while m.r16(q): path += chr(m.r16(q)); q += 2
                f = path[3:]
                if f == "PIONEER/rekordbox/RBFLTR.DAT": self.file = self.filter_file()
                else: self.file = self.stick.get("looks") if f == "XDJMODS/LOOKS.BIN" else None
                m.w32(HANDLE, HANDLE + 64); m.w8(HANDLE + 64 + 17, 0); m.w16(0x0C8D8028 + 0x20 * 12, 3)
                c.set_gr(0, HANDLE if self.file else 0)
            elif p == READ:
                d = self.file[self.fpos:self.fpos + g(6)]
                m.put(g(4), d); self.fpos += len(d); c.set_gr(0, len(d))
            elif p == SEEK:
                self.fpos = g(5); c.set_gr(0, 0)
            elif p == SLEEP:
                m.w32(SYSMS, m.r32(SYSMS) + 5)
            elif p == SHOW:
                self.shown.append((g(4), g(5), g(6), m.r32(COUNT)))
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
                self.insert(self.stick)
            if self.at == self.read:
                self.store()
            for _ in range(4):
                self.call("ls_tick")
                if self.m.r32(self.on) & 2: self.m.w32(self.on, 1)      # the engine has unpacked the look
                g = self.get(); self.seen.add(g["look"])     # what the screen showed since power-on
                if not self.hist or self.hist[-1][1:] != (g["look"], g["theme"]): self.hist.append((self.at / 5, g["look"], g["theme"]))

    def row(self, label, v):                                # turn a row to v
        q = self.sy["ut_tab"] + U.REC * (U.STOCK_N + U.ROWS.index(label))
        self.m.w32(q + 12, 1 - v); self.m.w32(q + 16, v); assert self.call("ut_commit", q) == 1; self.m.w32(q + 16, 0xFFFFFFFF)

    def mods(self, off):                                    # UTILITY > MODS, through the row itself
        import utility as U
        for i in range(U.STOCK_N, U.STOCK_N + U.NOURS):
            q = self.sy["ut_tab"] + U.REC * i
            if bytes(self.m.r8(self.m.r32(q) + k) for k in range(10)) == "MODS\0".encode("utf-16-le"):
                self.m.w32(q + 12, 1 - off); self.m.w32(q + 16, off)
                assert self.call("ut_commit", q) == 1
                self.m.w32(q + 16, 0xFFFFFFFF)

    def get(self):
        m = self.m
        nm = bytes(m.r8(self.name + i) for i in range(16)).split(b"\0")[0].decode()
        return dict(wave=m.r8(RO.MODE_ADDR), cues=m.r8(MS.MSHCCOL),
                    vinyl=m.r8(MS.MSHIDE), phase=m.r32(self.pm["pm_mode"]), qbv=m.r32(self.tw["tw_qv"]),
                    camelot=m.r32(self.cam), theme=m.r8(TS.TS_DATA + 32),
                    look=nm if m.r32(self.on) else "classic")

    def set(self, **k):
        m = self.m
        for n, v in k.items():
            if n in ("phase", "qbv", "camelot"):
                m.w32({"phase": self.pm["pm_mode"], "qbv": self.tw["tw_qv"], "camelot": self.cam}[n], v)
            elif n == "look":
                m.w32(self.on, int(v != "classic"))
                if v != "classic": m.put(self.name, v.encode().ljust(16, b"\0"))
            else:
                m.w8({"wave": RO.MODE_ADDR, "brake": MS.MSBRAKE, "gate": MS.MSGATE, "cues": MS.MSHCCOL,
                      "vinyl": MS.MSHIDE, "theme": TS.TS_DATA + 32, "off": MS.MSOFF}[n], v)


def link(a, b, sec):
    """a = player 1, b = player 2: each hears the other's status message"""
    for _ in range(int(sec * 5)):
        for x, y, p in ((a, b, 1), (b, a, 2)):
            for i, ch in enumerate(b"XDJ-700\0"): y.m.w8(REC + p * 0x11C + 0x0B + i, ch)
            if x.m.r32(MNT + 3 * 0xA4 + 8) == 2:       # its stick is there over the link: LOOKS.BIN can be read
                y.m.w32(MNT + p * 0x3FC + 3 * 0xA4 + 8, 2); y.m.w8(MNT + p * 0x3FC + 3 * 0xA4 + 4, 0x4C)
            for o in (0x114, 0x118): y.m.w32(REC + p * 0x11C + o, x.m.r32(REC + o))
        a.run(0.2); b.run(0.2)


hands = lambda d: (d.m.r8(MS.MSBRAKE), d.m.r8(MS.MSGATE))                               # noqa: E731


def rows(d):
    return [bytes(d.m.r8(d.m.r32(d.sy["ut_tab"] + U.REC * i) + k) for k in range(60)).decode("utf-16-le").split("\0")[0]
            for i in range(U.STOCK_N, d.m.r32(COUNT))]


def off_and_looks():
    """2026-12-23, real decks: the theme stayed with MODS OFF; the 3000 look showed before the saved one"""
    import utility as U
    A = dict(wave=2, cues=2, vinyl=1, phase=0, qbv=2, camelot=1, theme=4, look="retro")
    st = {"rating": [3, 0, 0], "looks": looks()}
    d = Deck(st); d.run(18); d.set(**A); d.run(1)
    m = d.m
    chk("all rows with MODS ON", rows(d) == list(U.ROWS))
    m.w32(MODEW, 6); m.w32(EDIT, 1); d.mods(1); d.run(1)
    chk("the list waits until the row is let go of", rows(d) == list(U.ROWS) and not d.shown)
    m.w32(EDIT, 0); d.run(1)
    chk("MODS OFF: only the MODS row is left, the bar on it", rows(d) == ["MODS"] and d.shown[:1] == [(10, 6, 1, 17)])
    chk("MODS OFF: the deck's own colors, no theme", d.get()["theme"] == 0)
    n = d.writes; d.run(8); chk(" and that is saved once", d.writes == n)
    q = d.sy["ut_tab"] + U.REC * U.STOCK_N                  # the row as the DJ turns it on again
    m.w32(q + 12, 1); m.w32(q + 16, 0); chk("the MODS row works from its new place", d.call("ut_commit", q) == 1 and m.r8(MS.MSOFF) == 0)
    m.w32(q + 16, 0xFFFFFFFF); d.run(1)
    chk("MODS ON: all rows and all settings are back", rows(d) == list(U.ROWS) and d.get() == A and d.shown[2:3] == [(9 + U.NOURS, 6, 1, 16 + U.NOURS)])
    chk(" painted again once the theme is there", len(d.shown) == 4)
    m.w32(MODEW, 1); d.mods(1); d.run(1)
    chk("UTILITY not open: nothing is painted", len(d.shown) == 4 and rows(d) == ["MODS"])
    d = Deck(st); d.run(25)
    chk("next session, MODS still OFF: no theme, one row", d.get()["theme"] == 0 and rows(d) == ["MODS"] and d.m.r8(MS.MSOFF) == 1)
    d.mods(0); d.run(1)
    chk("MODS ON there: the theme and the rest of last time", d.get() == A and rows(d) == list(U.ROWS))
    d = Deck(st); d.run(25)
    chk(f"power on: from the deck's own screen straight to the saved look {sorted(d.seen)}", d.seen == {"classic", "retro"} and d.get() == A)
    d = Deck(st); d.m.w32(d.on, 0); d.call("ls_tick"); d.m.w32(d.on, 1); d.run(25)      # so on the real firmware
    chk(" also when the engine is switched on after our first look", d.seen == {"classic", "retro"} and d.get() == A)
    d.set(look="classic"); d.run(1); d = Deck(st); d.run(25)
    chk("saved CLASSIC: no other look shows", d.seen == {"classic"})
    d.set(look="club"); d.run(1); d = Deck(st); d.run(8)
    chk("saved the mods file's look: there within 8 s", d.get()["look"] == "club")
    d = Deck({"looks": looks()}); d.run(20)
    chk("nothing saved anywhere: the mods file's look", d.get()["look"] == "club" and d.writes == 0)
    d = Deck({"in": False}); d.run(3); d.play(); d.run(1)
    chk("a track loaded early: it does not wait any longer", d.get()["look"] == "club")
    # 2026-12-23, second round: the start is quick, the look comes before the theme, no classic screen between two looks
    st = {"rating": [3, 0, 0], "looks": looks()}; d = Deck(st); d.run(18); d.set(**A); d.run(1)
    d = Deck(st); d.run(25); t = [x for x in d.hist if x[1:] == ("retro", 4)][0][0]
    chk(f"the start: classic, the look, then its theme {d.hist}", [x[1:] for x in d.hist] == [("classic", 0), ("retro", 0), ("retro", 4)])
    chk(f" done {t - 4:.1f} s after the stick is there", t - 4 < 2.5)
    q = d.sy["ut_tab"] + U.REC * (U.STOCK_N + U.ROWS.index("SCREEN LOOK"))
    def pick(v):
        d.m.w32(MODEW, 6); d.m.w32(q + 8, 3); d.m.w32(q + 12, 9); d.m.w32(q + 16, v); d.hist, d.shown = [], []
        d.call("ut_commit", q); d.m.w32(q + 16, 0xFFFFFFFF); d.run(3)
        return [x[1] for x in d.hist]
    chk("another look in UTILITY: the old one stays until it is there", pick(1) == ["retro", "club"] and len(d.shown) >= 1)
    pick(0); r0 = d.m.r32(d.sy["ut_lst"] + 4)
    chk("CLASSIC, then the look that is still in memory: read again like the others", pick(1) == ["classic", "club"] and d.m.r32(d.sy["ut_lst"] + 4) == r0 + 1)
    keep, st["looks"] = st["looks"], st["looks"][:-60] + b"x" + st["looks"][-59:]
    chk("a damaged look: the old one stays", pick(2)[-1] == "club" and d.get()["look"] == "club")
    del st["looks"]; pick(0); chk("the file is gone: the one in memory still works", pick(1)[-1] == "club")
    st["looks"] = keep; d = Deck(st, look=b"other"); d.run(25); d.set(look="retro"); d.run(1); d = Deck(st, look=b"other"); d.run(18); pick(0); d.m.w32(q + 16, 2); d.call("ut_commit", q); d.call("ls_tick"); d.m.w32(MODEW, 1); d.run(3)
    chk("UTILITY left while it loads: still comes", d.get()["look"] == "retro")
    # all USB sticks out
    d.run(1); d = Deck(st); d.run(25); on = d.get(); kept = list(st["rating"])
    d.play(); d.m.w32(MNT + 3 * 0xA4 + 8, 0); d.run(10)
    chk("USB out while a track is loaded: the mods stay", d.get() == on and d.m.r8(MS.MSOFF) == 0)
    d.m.w32(0x0BA3C050, 0); d.run(6)
    chk("no USB, no track: the mods go off, the theme too", d.m.r8(MS.MSOFF) == 1 and d.get()["theme"] == 0 and rows(d) == ["MODS"])
    d.mods(0); d.run(8); chk(" MODS ON by hand stays on", d.m.r8(MS.MSOFF) == 0 and d.get() == on)
    d.insert(st); d.run(12); d.m.w32(MNT + 3 * 0xA4 + 8, 0); d.run(6); off = d.m.r8(MS.MSOFF)
    d.insert(st); d.run(12); chk("USB in again: everything is back, nothing was saved", off == 1 and d.get() == on and st["rating"] == kept and d.m.r8(MS.MSOFF) == 0)
    d.m.w32(MNT + 3 * 0xA4 + 8, 0); d.m.w32(MNT + 2 * 0x3FC + 3 * 0xA4 + 8, 2); d.run(10)
    chk("another deck still has a USB: the mods stay on", d.m.r8(MS.MSOFF) == 0)


def linked():
    A = dict(wave=2, cues=2, vinyl=1, phase=0, qbv=2, camelot=1, theme=4, look="retro")
    B = dict(wave=0, cues=1, vinyl=0, phase=1, qbv=1, camelot=0, theme=2, look="club")

    def usb(**k):                                           # a stick with these settings saved on it
        st = {"rating": [3, 0, 0], "looks": looks()}
        d = Deck(st); d.run(18); d.set(**k); d.run(1)
        assert d.ours()
        return st
    none = lambda: {"in": False, "looks": looks()}          # noqa: E731
    first = Deck(none()).get()
    for pa in (1, 2):                                       # the deck with the USB is player 1 / player 2
        n = f"USB in deck {pa}"
        run = lambda x, y, t: link(*((x, y) if pa == 1 else (y, x)), t)                      # noqa: E731
        a, b = Deck(usb(**A), own=pa), Deck(none(), own=3 - pa)
        run(a, b, 25)
        chk(f"{n}, both switched on: both have its settings", a.get() == A and b.get() == A)
        chk(" and nothing is written", a.writes == 0)
        st = a.stick
        b.set(vinyl=0, qbv=3, brake=2); run(a, b, 6)
        now = dict(A, vinyl=0, qbv=3)
        chk(f"{n}: a change on the deck without USB reaches the other and is saved there", a.get() == now and b.get() == now and a.writes == 1 and hands(a)[0] == 2)
        a.set(cues=0, wave=1, theme=1, look="classic"); run(a, b, 8)
        now = dict(now, cues=0, wave=1, theme=1, look="classic")
        chk(f"{n}: and the other way round", a.get() == now and b.get() == now)
        a.mods(1); run(a, b, 3)
        chk(f"{n}: MODS OFF on both", b.m.r8(MS.MSOFF) == 1 and b.get() == a.get() == dict(now, wave=0, theme=0))
        b = Deck(none(), own=3 - pa); run(a, b, 20)
        chk(f"{n}: the other deck switched on later: gets what is on now", b.m.r8(MS.MSOFF) == 1 and b.get() == a.get())
        b.mods(0); run(a, b, 3); chk(f"{n}: MODS ON on both", a.get() == now and b.get() == now)
        c = Deck(st); c.run(25); chk(f"{n}: next session as it was, the brake as in the mods file", c.get() == now and hands(c)[0] == 0)

        a, b = Deck(usb(**A), own=pa), Deck(usb(**B), own=3 - pa)
        run(a, b, 30); w = A if pa == 1 else B
        chk("both have a USB, switched on together: player 1's on both", a.get() == w and b.get() == w)
        a, b = Deck(usb(**A), own=pa), Deck(usb(**B), own=3 - pa)
        a.run(25); run(a, b, 30)
        chk("both have a USB, one is running: its settings on both", a.get() == A and b.get() == A)
        c = Deck(b.stick); c.run(25); chk(" and saved on the other USB too", c.get() == A)
        a, b = Deck(usb(**A), own=pa), Deck(usb(**B), own=3 - pa)
        b.run(10); b.row("LINKED DECKS", 1); b.run(8); was = b.get(); run(a, b, 30)
        chk("OWN SETTINGS: each keeps its own", a.get() == A and b.get() == was)
        c = Deck(b.stick); c.run(25); d = Deck(usb(**A), own=pa); run(d, c, 1)
        c = Deck(b.stick, own=3 - pa); run(d, c, 30); chk(" also in the next session", c.get() == was and d.get() == A)
        a, b = Deck(usb(**A), own=pa), Deck({"rating": [2, 0, 1], "looks": looks()}, own=3 - pa)
        run(a, b, 30)
        chk("a USB with no saved settings on it: takes the other deck's, the DJ's own filter stays",
            b.get() == A and b.stick["rating"][0::2] == [2, 1])
        a, b = Deck(usb(**A), own=pa), Deck(none(), own=3 - pa)
        b.run(60); run(a, b, 25)
        chk("the deck without USB was on first: gets them, does not give its own", a.get() == A and b.get() == A)
        a, b = Deck(usb(**A), own=pa), Deck(none(), own=3 - pa)
        b.run(20); b.play(); run(a, b, 20)
        chk("a track is loaded there: still taken over", {**b.get(), "look": 0} == {**A, "look": 0})
        a, b = Deck(usb(**A), own=pa), Deck(none(), own=3 - pa)
        run(a, b, 25); b.play(); other = usb(**B); was = list(other["rating"])
        b.insert(other); run(a, b, 15)
        chk("a USB put in during the set: nothing changes, its saved settings stay", b.get() == A and a.get() == A and other["rating"] == was)
    # VINYL BRAKE LENGTH and HOT CUE GATE: every session starts with the mods file's
    st = usb(**A); a = Deck(st); a.run(25); was = list(st["rating"])
    a.set(brake=4, gate=1); a.run(5)
    chk("changing only the brake or the gate saves nothing", a.writes == 0 and st["rating"] == was)
    a.set(cues=1); a.run(1); c = Deck(st); c.run(25)
    chk("saved with another change: still not brought back", a.writes == 1 and c.get() == dict(A, cues=1) and hands(c) == (0, 0))
    a = Deck(st); a.run(5); a.set(brake=4); a.mods(1); a.mods(0)
    chk("MODS OFF and ON: the brake length of this session is back", hands(a)[0] == 4 and a.m.r32(MS.BRAKE_LIT) == 15 * MS.BRAKE_STOCK)
    # a deck still on 2.1's live sharing
    a = Deck(none(), own=2)
    for i, ch in enumerate(b"XDJ-700\0"): a.m.w8(REC + 0x11C + 0x0B + i, ch)
    v = 2 << 13
    a.m.w32(REC + 0x11C + 0x118, v | ((v ^ v >> 6 ^ v >> 12 ^ v >> 18 ^ v >> 24 ^ 0x2A) & 63) << 26); a.m.w32(REC + 0x11C + 0x114, 0x584D0009)
    a.run(20); chk("2.1 on the other deck: understood", a.get()["wave"] == 2)


def starting():
    """the app's STARTING SETTINGS (tools/start_settings.py) with saved ones: whichever was chosen last"""
    chk0 = lambda c: (c ^ c >> 6 ^ c >> 12 ^ c >> 18 ^ c >> 24 ^ 0x2A) & 63                 # noqa: E731
    word = lambda c: c | chk0(c) << 26                                                      # noqa: E731
    S1, S2 = word(1 << 13 | 1 << 15 | 2 << 16 | 3 << 8), word(2 << 13 | 1 << 15 | 2 << 16 | 1 << 8)      # RGB / 3-band, brake 4X, theme 3 / 1

    def on(st, w, look=b"club", sec=25):
        d = Deck(st, look=look); d.m.w32(d.sy["ut_start"], w); d.run(sec); return d
    st = {"rating": [3, 0, 0], "looks": looks()}
    d = on(st, S1)
    chk("starting settings: theme, waveform, brake", (d.get()["theme"], d.get()["wave"], hands(d)[0]) == (3, 1, 2))
    chk(" used once", d.m.r32(d.sy["ut_start"]) == 0 and d.m.r32(d.sy["ut_stn"]) == 1)
    d.set(theme=4, cues=2); d.run(2); d = on(st, S1)
    chk("changed on the deck: next time those, the brake from the app", d.get()["theme"] == 4 and d.get()["cues"] == 2 and hands(d)[0] == 2)
    w = d.writes; d.run(10); chk(" nothing written for it", w == d.writes == 0)
    d = on(st, S2)
    chk("the mods file written again with other starting settings: the app's", (d.get()["theme"], d.get()["wave"], d.get()["cues"]) == (1, 2, 0))
    d = on(st, S2); chk(" the next session too", d.get()["theme"] == 1)
    d = on(st, S2, look=b"retro"); chk("another look chosen in the app: that one", d.get()["look"] == "retro")
    d.set(look="club"); d.run(2); d = on(st, S2, look=b"retro"); chk(" then the deck's own choice again", d.get()["look"] == "club")
    # DAY LOOK FIRST: the change to the night look is not what is saved
    st = {"rating": [3, 0, 0], "looks": looks()}
    d = on(st, word(1 << 13 | 1 << 1), look=b"club day"); d.set(cues=1); d.run(2)
    d.m.w32(d.sy["ut_night"], d.m.r32(SYSMS)); d.run(8)
    chk("the night look comes", d.get()["look"] == "club")
    d.set(qbv=2); d.run(2); d = on(st, word(1 << 13 | 1 << 1), look=b"club day")
    chk("next session: the day look first, the other settings kept", d.get()["look"] == "club day" and (d.get()["cues"], d.get()["qbv"]) == (1, 2))


def main():
    if sys.argv[1:]:                                        # a part by itself: looks, linked
        {"looks": off_and_looks, "linked": linked, "start": starting}[sys.argv[1]]()
        print("RESULT:", "PASS" if not H.bad else f"{H.bad} FAILED")
        return H.bad != 0
    stick = {"rating": [4, 0, 1], "looks": looks()}         # the DJ's own filter: 4 stars, ticked
    d = Deck(stick)
    first = d.get()
    d.run(20)
    chk("a new stick, nothing changed: nothing written", d.writes == 0 and d.get() == first)
    mine = dict(wave=2, cues=2, vinyl=1, phase=0, qbv=2, camelot=1, theme=4, look="retro")
    d.set(**mine)
    d.run(0.4); chk(f"handed to the deck's writer at once ({d.writes})", d.writes == 1)
    chk("the DJ's own filter is untouched", stick["rating"][0] == 4 and stick["rating"][2] == 1)
    d.run(10); chk("and not again", d.writes == 1)

    d = Deck(stick)                                         # ---- power off, power on
    chk("power on: the mods file's settings", d.get() == first)
    d.run(25)
    chk(f"every setting is back: {d.get()}", d.get() == mine)
    chk("bringing them back writes nothing", d.writes == 0)
    d.set(vinyl=0, look="classic"); d.run(6)
    d = Deck(stick); d.run(5.4); d.set(cues=0); d.run(0.4)
    chk("a change right after the start is saved at once too (the stick has been read)", d.writes == 1)
    d.set(cues=2); d.run(1)
    d = Deck(stick); d.run(25)
    chk("next session: vinyl mode off and the classic screen are kept too", d.get() == dict(mine, vinyl=0, look="classic"))

    stick["rating"][:] = [2, 0, 0]; d.store(); d.run(6)     # the filter screen writes {stars, 0}
    chk("stars changed in the track filter: ours is put back, the stars stay",
        d.ours() and stick["rating"][0] == 2 and d.writes == 1)
    d.mods(1); d.run(1)
    chk("MODS OFF is saved", d.writes == 2 and d.m.r8(RO.MODE_ADDR) == 0)
    d = Deck(stick); d.run(25)
    chk("next session: MODS still OFF, no waveform colors", d.m.r8(MS.MSOFF) == 1 and d.m.r8(RO.MODE_ADDR) == 0)
    d.mods(0); d.run(1)
    chk("MODS ON: everything as it was", d.m.r8(MS.MSOFF) == 0 and d.get() == dict(mine, vinyl=0, look="classic"))
    d = Deck(stick); d.run(25); chk("next session: MODS ON", d.m.r8(MS.MSOFF) == 0)

    s2 = {"rating": [3, d.ours() ^ 0x10, 0], "looks": looks()}
    d = Deck(s2); d.run(25)
    chk("a damaged value is ignored", d.get() == first and d.writes == 0)
    d = Deck({"looks": looks()}); d.run(18); d.set(vinyl=1); d.run(6)
    chk("a stick without a filter file: saved, 3 stars unticked", d.writes == 1 and d.stick["rating"][0::2] == [3, 0])
    d = Deck({"looks": looks()}, takes=False); d.run(18); d.set(vinyl=1); d.run(6)
    for v in (0, 1): d.set(vinyl=v); d.run(5)
    chk(f"a deck that does not take it: tried once, then left alone ({d.writes})", d.writes == 1)
    d = Deck({"looks": looks(), "library": False}); d.run(18); d.set(vinyl=1); d.run(6)
    chk("a stick without a library: the deck has no filter store, nothing is tried", d.writes == 0)
    d.m.w32(MNT + 3 * 0xA4 + 8, 0); d.run(3); good = {"rating": [3, 0, 0], "looks": looks()}
    d.insert(good); d.run(15); d.set(cues=1); d.run(1)
    chk(" and a good stick after it is saved to", d.writes == 1 and d.ours())
    FW = 0x0981A298                                         # the writer's own record: +0x44 1 = waiting
    d.m.w32(FW, 0xFD031002); d.m.w32(FW + 0x44, 1); d.set(cues=0); d.run(1)
    chk("the deck's file writer is woken", d.writes == 2 and d.m.r32(FW + 0x44) == 2)
    d.m.w32(FW + 0x44, 1); d.run(3); chk(" only for a change", d.m.r32(FW + 0x44) == 1)
    d.m.w32(FW, 0); d.set(cues=1); d.run(1); chk(" and only if it is there", d.writes == 3 and d.m.r32(FW + 0x44) == 1)
    d = Deck({"in": False}); d.run(18); d.set(vinyl=1); d.run(20)
    chk("no stick: nothing written", d.writes == 0)
    s3 = {"rating": list(stick["rating"])}                  # LOOKS.BIN gone
    s3["rating"][1] = 0
    a = Deck(s3); a.run(18); a.set(look="retro", wave=2); a.run(6)
    d = Deck(s3); d.run(60)
    chk("the look is not on the stick: the rest is back, the old look stays", d.get() == dict(first, wave=2))
    off_and_looks()
    linked()
    starting()
    print("RESULT:", "PASS" if not H.bad else f"{H.bad} FAILED")
    return H.bad != 0


if __name__ == "__main__":
    sys.exit(main())
