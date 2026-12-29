#!/usr/bin/env python3
"""viewstyles.py -- our own screen styles for the view engine: CLUB, RETRO
and MINIMAL (playing screen + PERFORM), and the PERFORM screen for designs
made in the app's editor. Same blob as the CDJ styles (cdjview.py).

  club     dark booth: very big time and BPM, beat blocks, neon waveform
  retro    a 2000s CD player: glass display, LCD digits, dot letters
  minimal  the waveform, the time, the BPM; everything else behind the menu

    .venv/bin/python tools/viewengine/viewstyles.py club|retro|minimal OUT.png [--perform]
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import compile as C            # noqa: E402
import screen_spec as S        # noqa: E402
import cdjview as J            # noqa: E402

W, H = 800, 480
NAV = ("browse", "tag list", "info", "menu", "perform")


# ------------------------------------------------------- drawn lettering --
DOT = {}
for _c, _h in zip(map(chr, range(32, 127)), """
0000000000 00005F0000 0007000700 147F147F14 242A7F2A12 2313086462 3649562050 0008070300 001C224100 0041221C00
2A1C7F1C2A 08083E0808 0080703000 0808080808 0000606000 2010080402 3E5149453E 00427F4000 7249494946 2141494D33
1814127F10 2745454539 3C4A494931 4121110907 3649494936 464949291E 0000140000 0040340000 0008142241 1414141414
0041221408 0201590906 3E415D594E 7C1211127C 7F49494936 3E41414122 7F4141413E 7F49494941 7F09090901 3E41415173
7F0808087F 00417F4100 2040413F01 7F08142241 7F40404040 7F021C027F 7F0408107F 3E4141413E 7F09090906 3E4151215E
7F09192946 2649494932 03017F0103 3F4040403F 1F2040201F 3F4038403F 6314081463 0304780403 6159494D43 007F414141
0204081020 004141417F 0402010204 4040404040 0003070800 2054547840 7F28444438 3844444428 384444287F 3854545418
00087E0902 18A4A49C78 7F08040478 00447D4000 2040403D00 7F10284400 00417F4000 7C04780478 7C08040478 3844444438
FC18242418 18242418FC 7C08040408 4854545424 04043F4424 3C4040207C 1C2040201C 3C4030403C 4428102844 4C9090907C
4464544C44 0008364100 0000770000 0041360800 0201020402""".split()):
    DOT[_c] = [int(_h[i:i + 2], 16) for i in range(0, 10, 2)]
DOT["…"] = [0x40, 0, 0x40, 0, 0x40]
DOT["±"] = [0x44, 0x44, 0x5F, 0x44, 0x44]


class DotFont:
    """5x7 dot letters; size = dot pitch in px"""
    def __init__(self, z):
        self.z, self.size = z, 8 * z

    def getmetrics(self):
        return 7 * self.z, self.z

    def getlength(self, s):
        return 6 * self.z * len(s)

    def glyph(self, ch):
        z = self.z
        a = np.zeros((8 * z, 5 * z), np.uint8)
        for x, col in enumerate(DOT.get(ch, DOT["?"])):
            for y in range(8):
                if col >> y & 1:
                    q = z - (z > 2)                    # a gap between the dots
                    a[y * z:y * z + q, x * z:x * z + q] = 3
        if ch == " ":
            return 0, 0, 0, 0, 6 * z, b""
        return 5 * z, 8 * z, 0, -7 * z, 6 * z, a


class SegFont:
    """7-segment digits; size = digit height"""
    SEG = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc",
           "7": "abc", "8": "abcdefg", "9": "abcdfg", "-": "g", "W": "bcdef", "I": "bc", "D": "bcdeg", "E": "adefg",
           "R": "eg", "O": "cdeg", "P": "abefg"}

    def __init__(self, size):
        self.size = size
        self.w = int(round(size * 0.54))
        self.adv = int(round(size * 0.67))

    def getmetrics(self):
        return self.size, 0

    def _adv(self, ch):
        return int(round(self.size * 0.28)) if ch in ".:" else self.adv

    def getlength(self, s):
        return sum(self._adv(c) for c in s)

    def glyph(self, ch):
        k, h, w = 4, self.size, self.w
        if ch == " ":
            return 0, 0, 0, 0, self._adv(ch), b""
        im = Image.new("L", ((w + 4) * k, (h + 2) * k), 0)
        d = ImageDraw.Draw(im)
        t = max(2.0, h * 0.115)                        # stroke
        sl = 0.09                                      # slant
        g = max(0.5, t * 0.14)                         # gap between segments

        def P(pts):
            d.polygon([((x + (h - y) * sl) * k, (y + 1) * k) for x, y in pts], fill=255)

        def hor(y):
            P([(t * .5 + g, y), (t + g, y - t / 2), (w - t - g - h * sl, y - t / 2), (w - t * .5 - g - h * sl, y),
               (w - t - g - h * sl, y + t / 2), (t + g, y + t / 2)])

        def ver(x, y0, y1):
            P([(x, y0 + g), (x + t / 2, y0 + t / 2 + g), (x + t / 2, y1 - t / 2 - g), (x, y1 - g),
               (x - t / 2, y1 - t / 2 - g), (x - t / 2, y0 + t / 2 + g)])
        R = w - t / 2 - h * sl
        if ch in ".:":
            r = t * 0.62
            for y in ([h - r] if ch == "." else [h * 0.3, h * 0.72]):
                x = self._adv(ch) / 2 - r
                d.rectangle(((x) * k, (y - r + 1) * k, (x + 2 * r) * k, (y + r + 1) * k), fill=255)
        elif ch in "+±":
            hor(h / 2)
            P([(R / 2 + t * .2, h * .3), (R / 2 + t * 1.2, h * .3), (R / 2 + t * 1.2, h * .7), (R / 2 + t * .2, h * .7)])
            if ch == "±":
                hor(h * 0.9)
        else:
            for q in self.SEG.get(ch, "g"):
                {"a": lambda: hor(t / 2), "g": lambda: hor(h / 2), "d": lambda: hor(h - t / 2),
                 "f": lambda: ver(t / 2, t / 2, h / 2), "b": lambda: ver(R, t / 2, h / 2),
                 "e": lambda: ver(t / 2, h / 2, h - t / 2), "c": lambda: ver(R, h / 2, h - t / 2)}[q]()
        a = np.asarray(im.resize((w + 4, h + 2), Image.BOX), np.float32)
        q = np.clip(np.round(a / 85.0), 0, 3).astype(np.uint8)
        return w + 4, h + 2, 0, -h - 1, self._adv(ch), q


def put(img, xy, s, f, fill, anchor="la"):
    """draw with a DotFont / SegFont"""
    w = f.getlength(s)
    asc, desc = f.getmetrics()
    x = xy[0] - (w / 2 if anchor[0] == "m" else w if anchor[0] == "r" else 0)
    y = xy[1] + {"a": asc, "m": (asc - desc) / 2, "s": 0}[anchor[1]]
    for ch in s:
        gw, gh, dx, dy, adv, a = f.glyph(ch)
        if gw:
            img.paste(Image.new("RGB", (gw, gh), fill), (int(round(x + dx)), int(round(y + dy))),
                      Image.fromarray((np.asarray(a) * 85).astype(np.uint8), "L"))
        x += adv


# ----------------------------------------------------------------- styles --
class Style(J.Skin):
    """one look: colours, font, pads. NAME, FONT (tools/fonts id) and the
    colours are all a style has to set; build() makes both its screens."""
    NAME, FONT = "style", "outfit"
    LOW, MID, HIGH = (24, 96, 222), (226, 140, 40), (245, 240, 225)
    WARN = (235, 60, 60)
    BARBG = (20, 21, 24)                # top bar
    NAVBG = (44, 46, 51)
    CHIP, CHIPINK = (30, 110, 235), (255, 255, 255)
    DIMC = (70, 72, 78)
    WSTYLE, PLAYHEAD, PPX, WSIZE = "bands", 0.5, 1.2, 0.95
    TOP = 50
    caps = True
    STEP = 48

    def __init__(self):
        self.p = S.Painter(S.clean({"name": "x", "font": self.FONT, "radius": 4, "caps": True, "colors": {},
                                    "items": [{"type": "panel", "x": 0, "y": 0, "w": 8, "h": 8}]}),
                           Image.new("RGB", (8, 8)))

    def B(self, z):
        return self.F(z, 500)

    def F(self, size, weight=500):
        return self.p.F(size, weight)

    def text(self, dd, xy, s, f, fill, anchor="mm"):
        if hasattr(f, "glyph"):
            put(dd._image, xy, s, f, fill, anchor)
        else:
            J.V.text(dd, xy, s, f, fill=fill, anchor=anchor)

    # ---- shared pieces
    def start(self):
        self.img = Image.new("RGB", (W, H), self.BG)
        R = self.R = J._Rec(self.img)
        self.d = R.d
        return R

    def label(self, xy, s, *a, **k):
        if s == "BPM":                                 # UTILITY > VINYL MIXING MODE hides it
            self.R.patch(lambda: self._label(xy, s, *a, **k))
        else:
            self._label(xy, s, *a, **k)

    def _label(self, xy, s, z=12, col=None, anchor="la"):
        self.text(self.d, xy, s, self.F(z, 600), col or self.LAB, anchor)

    def navkey(self, dd, r, s):
        self.box(dd, r, self.NAVBG, None, self.RAD)
        ln = s.upper().split(" ")
        for i, q in enumerate(ln):
            self.text(dd, ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2 + (i - (len(ln) - 1) / 2) * 13), q,
                      self.F(12, 600), self.WHITE)

    def burger(self, x, y):
        for k in range(3):
            self.d.line((x, y + k * 7, x + 20, y + k * 7), fill=getattr(self, "PLASTIC", self.WHITE), width=2)

    def menurow(self, dd, r, lit, k):
        dd.rectangle(r, fill=self.MENU)
        dd.line((r[0] + 8, r[3], r[2] - 8, r[3]), fill=self.DIMC)
        col = self.ACC if lit else self.WHITE
        cy = (r[1] + r[3]) / 2
        lab = {"call <": "CALL / 1/2X", "call >": "CALL / 2X"}.get(k, k.upper())
        self.text(dd, (r[0] + 14, cy), lab, self.F(13, 600), col, "lm")
        if k in ("call <", "call >"):
            J._tri(dd, (r[2] - 32, cy - 9, r[2] - 16, cy + 9), k == "call <", col)
        elif lit:
            dd.ellipse((r[2] - 24, cy - 4, r[2] - 16, cy + 4), fill=self.ACC)

    def topbar(self, names, perf, nav=NAV):
        """source chip, title, length / BPM / key, deck keys, the menu icon
        (names = what its list holds)"""
        R, d, T = self.R, self.d, self.TOP
        d.rectangle((0, 0, W, T - 1), fill=self.BARBG)
        self.box(d, (0, 0, 52, T - 1), self.CHIP, None, 0)
        d.rectangle((21, 15, 31, 27), outline=self.CHIPINK)
        d.rectangle((23, 9, 29, 15), outline=self.CHIPINK)
        self.text(d, (26, 38), "USB", self.F(12, 600), self.CHIPINK)
        R.control("usb", (0, 0, 52, T))
        tw, gap = 60, 4
        xf = 752 - len(nav) * (tw + gap)
        for i, k in enumerate(nav):
            r = (xf + i * (tw + gap), 5, xf + i * (tw + gap) + tw, T - 6)
            self.navkey(d, r, k)
            R.control(k, r)
        R.text((62, 3, xf - 8, 28), (62, 5), [("title", 20, 500, self.WHITE, None)], "la")
        z = 15
        R.text((62, 28, 116, T), (62, 30), [("len", z, 400, self.LAB, None)], "la")
        R.text((122, 28, 178, T), (122, 30), [("bpm", z, 400, self.LAB, None), ("bpm2", z, 400, self.LAB, None)], "la")
        R.text((182, 28, xf - 8, T), (182, 30), [("key", z, 400, self.LAB, None), ("keyfrom", 13, 400, self.LAB, None)], "la")
        self.burger(764, 18)
        if perf:
            names = [n for n in names if n not in ("memory", "call <", "call >")]
        rh = 32
        x0, y0, w = 580, T, 210
        items = [(k, (x0 + 1, y0 + 1 + i * rh, x0 + w - 1, y0 + (i + 1) * rh)) for i, k in enumerate(names)]
        R.menu((752, 0, 799, T), (x0, y0, x0 + w, y0 + 1 + len(names) * rh), items, self.MENU, self.menurow)

    def wave(self, y0, y1, box=None):
        x0, x1 = box or (0, W)
        R, d = self.R, self.d
        px = x0 + int((x1 - x0) * self.PLAYHEAD)
        c = {"bg": self.WBG, "low": self.LOW, "mid": self.MID, "high": self.HIGH, "dim": self.LAB,
             "text": self.ACC, "accent": self.WBG}
        mix = lambda a, t: S._mix(self.WBG, a, t)     # noqa: E731
        R.rec.append({"kind": "waveform", "box": (x0, y0, x1, y1), "playhead": self.PLAYHEAD, "zoom": 2,
                      "style": self.WSTYLE, "played": 0.5, "c": c, "ppx": self.PPX, "size": self.WSIZE,
                      "pcols": [mix(v, 0.5) for v in (self.LOW, self.MID, self.HIGH)]})
        d.rectangle((x0, y0, x1 - 1, y1), fill=self.WBG)
        d.line((px, y0, px, y1), fill=self.HIGH, width=2)

    WBG = (0, 0, 0)

    def over(self, y0, y1, x0=8, x1=792):
        c = {"bg": self.BG, "panel": self.BG, "low": self.LOW, "mid": self.MID, "high": self.HIGH,
             "dim": self.DIMC, "head": self.WHITE}
        self.R.rec.append({"kind": "overview", "box": (x0, y0, x1, y1), "tile": False, "c": c, "style": 1})
        self.R.control("needle", (x0, y0, x1, y1))

    def ruler(self, y, play, x0, x1, master, col):
        self.R.rec.append({"kind": "ruler", "box": (x0, y - 8 if master else y - 2, x1, y + 2 if master else y + 8),
                           "line": y - 1, "play": play, "step": self.STEP, "down": not master, "master": master,
                           "c": col, "tick": self.LAB, "bar": self.WARN})

    def blocks(self, y0, y1, x0=8, x1=792, gap=6):
        w = (x1 - x0 - 3 * gap) / 4
        self.R.rec.append({"kind": "dots", "x": int(x0 + w / 2), "y": (y0 + y1) // 2, "r": int(w / 2),
                           "step": int(w + gap), "n": 4, "hh": (y1 - y0) // 2, "on": self.ACC,
                           "off": self.DIMC, "line": self.HIGH})

    def key(self, which, r, label=None, z=13, on=None):
        """a deck button with a light"""
        on = on or self.ACC

        def f(dd, q, lit):
            self.box(dd, q, on if lit else self.NAVBG, None, self.RAD)
            self.text(dd, ((q[0] + q[2]) / 2, (q[1] + q[3]) / 2), label or which.upper(), self.F(z, 600),
                      self.INK if lit else self.WHITE)
        self.R.button(which, r, f)

    def num(self, box, xy, segs, anchor="ls"):
        self.R.text(box, xy, segs, anchor)

    def small(self, x, y, perf):
        """player, track, key, tempo, range, MT in one row of small boxes"""
        R = self.R
        self.label((x, y), "PLAYER")
        self.num((x, y + 14, x + 40, y + 44), (x, y + 40), [("player", 26, 400, self.WHITE, None)])
        R.have["player"] = (x, y, x + 44, y + 44)
        self.label((x + 62, y), "TRACK")
        self.num((x + 62, y + 14, x + 118, y + 44), (x + 62, y + 40), [("trackno", 26, 400, self.WHITE, None)])
        R.have["track"] = (x + 62, y, x + 118, y + 44)

    def tempo(self, x, y, col=None):
        """TEMPO label, value, range key, MT light: 200 x 44"""
        R = self.R
        self.label((x, y), "TEMPO")
        self.num((x, y + 14, x + 106, y + 46), (x, y + 40), [("tempo", 24, 400, self.WHITE, None),
                                                              ("lit%", 14, 400, self.LAB, None)])
        r = (x + 110, y + 12, x + 154, y + 40)
        self.box(self.d, r, self.BG, self.EDGE, min(self.RAD, 4))
        self.num((r[0] + 2, r[1] + 2, r[2] - 1, r[3] - 1), ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2),
                 [("range", 15, 500, self.WHITE, None)], "mm")
        R.control("range", r)
        r = (x + 158, y + 12, x + 196, y + 40)
        self.box(self.d, r, self.BG, self.EDGE, min(self.RAD, 4))
        self.num((r[0] + 2, r[1] + 2, r[2] - 1, r[3] - 1), ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2),
                 [("mt", 15, 600, self.ACC, self.OFFINK)], "mm")

    # ---- screens
    MENUALL = ("vinyl brake", "memory", "call <", "call >", "rekordbox", "link")

    def perform(self):
        """PERFORM: the same arrangement for every style"""
        self.start()
        self.topbar(self.MENUALL, True)
        T = self.TOP
        self.R.clear((0, T, W - 1, 236), self.WBG)
        self.phase(T + 4, True)
        self.wave(T + 46, 226)
        J._panel(self.R, self, 234, 262, 268, 332)
        self.info(338)
        self.over(420, 467, 82, 790)
        self.key("quantize", (10, 412, 74, 437), "QUANT", 12, self.WARN)
        self.key("slip", (10, 441, 74, 466), None, 12)
        return self.R

    def phase(self, y, small=False):
        """the linked deck's row over ours: number, BPM, ruler"""
        d, px = self.d, int(W * self.PLAYHEAD)
        o2 = self.ACC
        self.R.patch(lambda: self.box(d, (8, y + 2, 25, y + 19), o2, None, min(self.RAD, 3)))
        self.num((8, y + 2, 25, y + 19), (17, y + 11), [("peer", 14, 600, self.INK, None)], "mm")
        self.num((32, y + 1, 92, y + 20), (32, y + 11), [("peerbpm", 15, 500, o2, None)], "lm")
        self.num((32, y + 21, 92, y + 40), (32, y + 31), [("cuebars", 15, 500, self.WHITE, None)], "lm")
        self.num((148, y + 21, 192, y + 40), (150, y + 31), [("cuetime", 15, 500, self.WHITE, None)], "lm")
        self.label((96, y + 11), "BPM", 12, o2, "lm")
        self.label((96, y + 31), "TO CUE", 12, self.LAB, "lm")
        self.ruler(y + 12, px, 194, 792, True, o2)
        self.ruler(y + 28, px, 194, 792, False, self.WHITE)
        self.R.patch(lambda: d.line((px, y, px, y + 38), fill=self.HIGH, width=2))

    def info(self, y):
        """the row of numbers under the pads (78 px)"""
        self.small(10, y + 6, True)
        self.label((146, y + 6), "REMAIN")
        self.num((206, y + 4, 262, y + 20), (208, y + 6), [("loop", 12, 600, self.ACC, None)], "la")
        self.num((144, y + 20, 350, y + 72), (146, y + 62), [("time", 46, 400, self.WHITE, self.WARN),
                                                             ("ms3", 22, 400, self.LAB, self.WARN)])
        self.R.control("time", (144, y + 4, 350, y + 72))
        self.tempo(360, y + 14)
        self.label((574, y + 6), "BPM")
        self.num((572, y + 20, 686, y + 72), (652, y + 62), [("bpm", 44, 400, self.ACC, None),
                                                             ("bpm2", 22, 400, self.ACC, None)], "ps")
        self.key("sync", (692, y + 8, 792, y + 38))
        self.key("master", (692, y + 42, 792, y + 72))

    def main(self):
        raise NotImplementedError

    def compile(self, perf):
        R = self.perform() if perf else self.main()
        missing = [k for k in list(S.CONTROLS) + list(S.INDICATORS) if k not in R.have
                   and not (perf and k in ("memory", "call <", "call >"))]
        assert not missing, (self.NAME, perf, missing)
        self.p.rec = R.rec
        self.p.F = self.F if type(self).F is not Style.F else self.p.F
        return C.build(R.img, self.p, R.have, self.BG, self.ACC)


class Club(Style):
    NAME, FONT = "club", "lexend"
    BG = WBG = (0, 0, 0)
    WHITE, LAB = (255, 255, 255), (190, 192, 200)
    ACC, INK = (190, 255, 40), (0, 0, 0)                  # acid green
    LOW, MID, HIGH = (235, 20, 120), (255, 140, 20), (255, 255, 255)
    CHIP, CHIPINK = (190, 255, 40), (0, 0, 0)
    BARBG, NAVBG = (14, 14, 18), (38, 38, 46)
    PAD, EDGE = (34, 34, 42), (80, 80, 94)
    TABON, TABINK, TABOFF = (190, 255, 40), (0, 0, 0), (34, 34, 42)
    FXON, FXEDGE = (235, 20, 120), (80, 80, 94)
    DIMC, MENU, RAD = (40, 40, 48), (24, 24, 30), 6
    METER = [(190, 255, 40), (190, 255, 40), (255, 140, 20), (235, 20, 120), (34, 34, 42), (255, 255, 255)]
    WSIZE = 0.98

    def main(self):
        self.start()
        self.topbar(self.MENUALL, False)
        self.phase(54)
        self.wave(98, 238)
        self.blocks(246, 262)
        self.label((10, 270), "REMAIN", 13)
        self.num((78, 268, 140, 286), (80, 270), [("loop", 13, 600, self.ACC, None)], "la")
        self.num((6, 286, 470, 371), (8, 360), [("time", 104, 600, self.WHITE, self.WARN),
                                                ("ms3", 40, 500, self.LAB, self.WARN)])
        self.R.control("time", (6, 268, 440, 380))
        self.label((784, 270), "BPM", 13, None, "ra")
        self.num((480, 286, 798, 371), (718, 360), [("bpm", 104, 600, self.ACC, None),
                                                    ("bpm2", 48, 500, self.ACC, None)], "ps")
        y = 372
        self.small(10, y, False)
        self.label((146, y), "KEY")
        self.num((146, y + 14, 216, y + 46), (146, y + 40), [("key", 26, 500, self.ACC, None)])
        self.tempo(228, y)
        for i, k in enumerate(("sync", "master", "quantize", "slip")):
            self.key(k, (436 + i * 90, y + 6, 436 + i * 90 + 84, y + 40), None, 13, self.WARN if k == "quantize" else None)
        self.over(421, 467)
        return self.R


class Minimal(Style):
    NAME, FONT = "minimal", "figtree"
    BG = WBG = (10, 11, 13)
    WHITE, LAB = (236, 238, 242), (150, 155, 165)
    ACC, INK = (236, 238, 242), (10, 11, 13)
    LOW, MID, HIGH = (60, 66, 78), (200, 206, 216), (255, 255, 255)
    WSTYLE, PLAYHEAD, PPX = "mono", 0.5, 1.6
    CHIP, CHIPINK = (10, 11, 13), (150, 155, 165)
    BARBG = NAVBG = (10, 11, 13)
    PAD, EDGE = (22, 24, 28), (44, 48, 56)
    TABON, TABOFF, TABINK = (44, 48, 56), (10, 11, 13), (255, 255, 255)
    FXON, FXEDGE = (90, 98, 112), (44, 48, 56)
    OFFINK = (84, 90, 100)
    DIMC, MENU, RAD = (34, 37, 43), (22, 24, 28), 4
    METER = [(92, 98, 110), (140, 146, 158), (196, 201, 210), (255, 255, 255), (26, 28, 33), (255, 255, 255)]
    MSTYLE = 3

    def display(self, dd, q, edge=None):
        dd.rectangle(q, fill=self.BG)

    def main(self):
        self.start()
        self.topbar(("tag list", "info", "menu", "quantize", "slip", "vinyl brake", "memory",
                     "call <", "call >", "rekordbox", "link", "sync", "master"), False, ("browse", "perform"))
        self.wave(64, 330)
        self.num((20, 334, 80, 350), (22, 336), [("loop", 13, 600, self.WARN, None)], "la")
        self.num((18, 344, 330, 418), (20, 406), [("time", 72, 300, self.WHITE, self.WARN),
                                                  ("ms3", 28, 300, self.LAB, self.WARN)])
        self.R.control("time", (18, 340, 330, 418))
        self.num((540, 344, 796, 418), (736, 406), [("bpm", 72, 300, self.WHITE, None),
                                                    ("bpm2", 36, 300, self.LAB, None)], "ps")
        cx = 428
        self.num((cx - 70, 352, cx + 70, 384), (cx, 378), [("key", 26, 400, self.WHITE, None)], "ms")
        self.num((cx - 96, 388, cx + 14, 416), (cx + 8, 410), [("tempo", 20, 400, self.LAB, None),
                                                               ("lit%", 14, 400, self.LAB, None)], "rs")
        self.num((cx + 18, 388, cx + 62, 416), (cx + 22, 410), [("range", 18, 400, self.LAB, None)])
        self.R.control("range", (cx + 18, 386, cx + 62, 418))
        self.num((cx + 66, 388, cx + 96, 416), (cx + 70, 410), [("mt", 18, 600, self.WHITE, self.DIMC)])
        # small numbers, top left of the waveform: player and track
        self.num((8, 52, 28, 70), (10, 54), [("player", 14, 500, self.LAB, None)], "la")
        self.R.have["player"] = (8, 52, 28, 70)
        self.num((34, 52, 70, 70), (36, 54), [("trackno", 14, 500, self.LAB, None)], "la")
        self.R.have["track"] = (34, 52, 70, 70)
        self.over(422, 467, 20, 780)
        return self.R


class Retro(Style):
    """2000s CD player: dark plastic, a glass display with LCD digits"""
    NAME, FONT = "retro", "redhat"
    BG = (46, 48, 54)
    WBG = GL = (3, 12, 18)                                # the glass
    WHITE, LAB = (120, 235, 255), (86, 168, 186)          # lit segments, labels
    ACC, INK = (255, 150, 40), (20, 14, 6)
    LOW, MID, HIGH = (40, 120, 140), (110, 225, 245), (200, 250, 255)
    WARN = (255, 70, 50)
    WSTYLE, PPX = "mono", 2.0
    CHIP, CHIPINK = (46, 48, 54), (230, 232, 236)
    BARBG, NAVBG = (46, 48, 54), (74, 77, 85)
    PAD, EDGE = (70, 73, 81), (110, 114, 124)
    PADHI = (124, 128, 138)
    TABON, TABOFF, TABINK = (255, 150, 40), (60, 62, 69), (20, 14, 6)
    FXON, FXEDGE = (255, 150, 40), (86, 168, 186)
    SHORTFX = True
    GHOST = (9, 30, 38)
    OFFINK = (140, 144, 152)
    DIMC, MENU, RAD = (12, 40, 50), (60, 62, 69), 3
    W = 1                                                 # live pad texts: dots
    METER = [(120, 235, 255), (120, 235, 255), (255, 150, 40), (255, 70, 50), (9, 30, 38), (200, 250, 255)]
    MSTYLE = 1                                            # LCD segments

    def display(self, dd, q, edge=None):
        """a piece of the glass, let into the plastic"""
        dd.rectangle(q, fill=(22, 23, 27))
        dd.line((q[0], q[3], q[2], q[3]), fill=(92, 95, 104))
        dd.rectangle((q[0] + 3, q[1] + 3, q[2] - 3, q[3] - 4), fill=self.GL)

    def shown(self):
        return Retro.WHITE, Retro.LAB

    def bignum(self, h):
        return max(34, min(62, int(h * .42))), 7           # LCD digits
    PLASTIC = (230, 232, 236)

    def F(self, size, weight=500):
        """weight 7 = LCD digits, 1 = dot letters (size -> dot pitch)"""
        k = ("r", size, weight)
        if k not in self.p._f:
            self.p._f[k] = (SegFont(size) if weight == 7 else DotFont(max(1, int(round(size / 8)))) if weight == 1
                            else S.Painter.F(self.p, size, weight))
        return self.p._f[k]

    def _label(self, xy, s, z=12, col=None, anchor="la"):
        self.text(self.d, xy, s, self.F(11, 700), col or self.LAB, anchor)

    def key3(self, dd, r, on=None):
        """a plastic key with a bevel"""
        c = on or self.NAVBG
        hi, lo = S._mix(c, (255, 255, 255), 0.28), S._mix(c, (0, 0, 0), 0.4)
        J.V.rbox(dd, r, fill=lo, rad=4)
        J.V.rbox(dd, (r[0], r[1], r[2] - 1, r[3] - 2), fill=hi, rad=4)
        J.V.rbox(dd, (r[0] + 1, r[1] + 2, r[2] - 2, r[3] - 3), fill=c, rad=3)

    def face(self, dd, r, st, on=None, alt=(150, 40, 34)):
        self.key3(dd, r, self.PAD if st == 0 else (on or self.ACC) if st == 1 else alt)

    def tab(self, dd, r, st):
        self.key3(dd, r, self.TABON if st else self.TABOFF)

    def navkey(self, dd, r, s):
        self.key3(dd, r)
        ln = s.upper().split(" ")
        for i, q in enumerate(ln):
            self.text(dd, ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2 + (i - (len(ln) - 1) / 2) * 13), q,
                      self.F(11, 700), self.PLASTIC)

    def key(self, which, r, label=None, z=12, on=None):
        on = on or self.ACC

        def f(dd, q, lit):                                # a lamp above the name
            self.key3(dd, q)
            cx = (q[0] + q[2]) / 2
            dd.rectangle((cx - 13, q[1] + 5, cx + 13, q[1] + 9), fill=on if lit else (28, 30, 34))
            self.text(dd, (cx, (q[1] + q[3]) / 2 + 4), label or which.upper(), self.F(11, 700), self.PLASTIC)
        self.R.button(which, r, f)

    def glass(self, r):
        d = self.d
        d.rectangle((r[0] - 3, r[1] - 3, r[2] + 3, r[3] + 3), fill=(22, 23, 27))
        d.line((r[0] - 3, r[3] + 4, r[2] + 3, r[3] + 4), fill=(92, 95, 104))
        d.rectangle(r, fill=self.GL)

    def ghost(self, xy, s, size, anchor="ls"):
        """the unlit segments behind a number"""
        put(self.img, xy, s, self.F(size, 7), self.GHOST, anchor)

    def lcd(self, box, xy, src, size, sample, col=None, warn=None, anchor="ls", more=()):
        if src == "bpm":
            self.R.patch(lambda: self.ghost(xy, sample, size, anchor))
        else:
            self.ghost(xy, sample, size, anchor)
        self.num(box, xy, [(src, size, 7, col or self.WHITE, warn), *more], anchor)

    def topbar(self, names, perf, nav=NAV):
        R, d, T = self.R, self.d, self.TOP
        d.rectangle((0, 0, W, T - 1), fill=self.BARBG)
        self.key3(d, (4, 4, 58, T - 6))
        self.text(d, (31, 23), "USB", self.F(12, 700), self.PLASTIC)
        R.control("usb", (0, 0, 60, T))
        tw, gap = 68, 5
        for i, k in enumerate(nav):
            r = (380 + i * (tw + gap), 4, 380 + i * (tw + gap) + tw, T - 6)
            self.navkey(d, r, k)
            R.control(k, r)
        self.burger(766, 17)
        # the maker's plate: the title lives on the glass
        self.glass((68, 7, 368, T - 9))
        R.text((72, 9, 366, T - 10), (74, 17), [("title", 16, 1, self.WHITE, None)], "la")
        if perf:
            names = [n for n in names if n not in ("memory", "call <", "call >")]
        rh, x0, w = 32, 580, 210
        items = [(k, (x0 + 1, T + 1 + i * rh, x0 + w - 1, T + (i + 1) * rh)) for i, k in enumerate(names)]
        R.menu((752, 0, 799, T), (x0, T, x0 + w, T + 1 + len(names) * rh), items, self.MENU, self.menurow)

    def menurow(self, dd, r, lit, k):
        keep = self.WHITE
        self.WHITE = self.PLASTIC
        try:
            Style.menurow(self, dd, r, lit, k)
        finally:
            self.WHITE = keep

    def main(self):
        R, d = self.start(), self.d
        self.topbar(self.MENUALL, False)
        self.glass((8, 58, 791, 420))
        self.phase(62)
        self.wave(106, 236, (10, 790))
        self.blocks(242, 252, 14, 786)
        for x in (330, 600):
            d.line((x, 262, x, 414), fill=self.DIMC)
        self.label((18, 260), "REMAIN")
        self.num((80, 258, 130, 274), (82, 259), [("loop", 8, 1, self.ACC, None)], "la")
        self.lcd((14, 274, 212, 340), (18, 334), "time", 58, "88:88", warn=self.WARN)
        self.ghost((214, 334), ".888", 30)
        self.num((212, 300, 328, 338), (214, 334), [("ms3", 30, 7, self.WHITE, self.WARN)])
        R.control("time", (10, 258, 328, 340))
        self.label((346, 260), "BPM")
        self.lcd((342, 274, 472, 340), (470, 334), "bpm", 58, "888", anchor="rs")
        R.patch(lambda: self.ghost((474, 334), ".8", 40))
        self.num((472, 290, 560, 338), (474, 334), [("bpm2", 40, 7, self.WHITE, None)])
        self.label((616, 260), "TEMPO")
        self.ghost((764, 310), "+88.88", 32, "rs")
        self.num((612, 274, 766, 314), (764, 310), [("tempo", 32, 7, self.WHITE, None)], "rs")
        self.label((768, 300), "%")
        self.box(d, (616, 318, 690, 338), self.GL, self.LAB, 2)
        self.num((618, 319, 689, 337), (653, 328), [("range", 16, 1, self.ACC, None)], "mm")
        R.control("range", (616, 314, 690, 342))
        self.num((700, 318, 790, 338), (704, 328), [("mt", 16, 1, self.ACC, self.DIMC)], "lm")
        self.label((736, 323), "M.TEMPO", 11)
        # second line of the display: player, track, key + overview
        d.line((10, 346, 789, 346), fill=self.DIMC)
        self.label((18, 352), "PLAYER")
        self.lcd((14, 366, 64, 396), (22, 392), "player", 26, "8")
        R.have["player"] = (14, 350, 64, 396)
        self.label((74, 352), "TRACK")
        self.lcd((70, 366, 124, 396), (74, 392), "trackno", 26, "88")
        R.have["track"] = (70, 350, 124, 396)
        self.label((134, 352), "KEY")
        self.num((130, 366, 186, 396), (134, 392), [("key", 24, 1, self.WHITE, None)])
        self.num((112, 399, 199, 414), (114, 410), [("keyfrom", 11, 500, self.LAB, None)])
        c = {"bg": self.GL, "panel": self.GL, "low": self.MID, "mid": self.MID, "high": self.MID,
             "dim": self.LAB, "head": self.ACC}
        R.rec.append({"kind": "overview", "box": (200, 352, 782, 416), "tile": False, "c": c, "style": 1,
                      "pcols": [self.LOW] * 3})
        R.control("needle", (200, 352, 782, 416))
        for i, k in enumerate(("sync", "master", "quantize", "slip")):
            self.key(k, (12 + i * 196, 426, 12 + i * 196 + 188, 466), None, 12, self.WARN if k == "quantize" else None)
        return R

    def phase(self, y, small=False):
        d, px = self.d, int(W * self.PLAYHEAD)
        self.R.patch(lambda: d.rectangle((16, y + 2, 34, y + 19), fill=self.ACC))
        self.num((16, y + 2, 34, y + 19), (25, y + 11), [("peer", 12, 700, self.INK, None)], "mm")
        self.num((42, y + 1, 104, y + 20), (42, y + 11), [("peerbpm", 16, 1, self.ACC, None)], "lm")
        self.num((42, y + 21, 104, y + 40), (42, y + 31), [("cuebars", 16, 1, self.WHITE, None)], "lm")
        self.num((158, y + 21, 212, y + 40), (160, y + 31), [("cuetime", 16, 1, self.WHITE, None)], "lm")
        self.label((108, y + 11), "BPM", 11, self.ACC, "lm")
        self.label((108, y + 31), "TO CUE", 11, None, "lm")
        self.ruler(y + 12, px, 216, 784, True, self.ACC)
        self.ruler(y + 28, px, 216, 784, False, self.LAB)
        self.R.patch(lambda: d.line((px, y, px, y + 38), fill=self.HIGH, width=2))

    def perform(self):
        R, d = self.start(), self.d
        self.topbar(self.MENUALL, True)
        self.glass((4, 56, 795, 226))
        self.phase(58, True)
        self.wave(100, 222, (6, 794))
        keep = self.BG, self.WHITE, self.LAB
        self.WHITE, self.LAB = self.PLASTIC, (205, 208, 214)
        J._panel(R, self, 234, 262, 268, 332)
        self.BG, self.WHITE, self.LAB = keep
        self.glass((4, 340, 795, 469))
        y = 344
        self.label((14, y), "PLAYER")
        self.lcd((10, y + 12, 60, y + 40), (18, y + 38), "player", 24, "8")
        R.have["player"] = (10, y, 60, y + 40)
        self.label((66, y), "TRACK")
        self.lcd((62, y + 12, 116, y + 40), (66, y + 38), "trackno", 24, "88")
        R.have["track"] = (62, y, 116, y + 40)
        self.label((140, y), "REMAIN")
        self.num((198, y - 2, 248, y + 12), (200, y - 1), [("loop", 8, 1, self.ACC, None)], "la")
        self.lcd((136, y + 14, 266, y + 58), (140, y + 54), "time", 38, "88:88", warn=self.WARN)
        self.ghost((268, y + 54), ".888", 22)
        self.num((266, y + 28, 346, y + 58), (268, y + 54), [("ms3", 22, 7, self.WHITE, self.WARN)])
        R.control("time", (136, y, 346, y + 58))
        self.label((362, y), "TEMPO")
        self.ghost((470, y + 40), "+88.88", 24, "rs")
        self.num((356, y + 12, 472, y + 44), (470, y + 40), [("tempo", 24, 7, self.WHITE, None)], "rs")
        self.num((362, y + 44, 420, y + 62), (364, y + 46), [("range", 16, 1, self.ACC, None)], "la")
        R.control("range", (360, y + 42, 420, y + 64))
        self.num((430, y + 44, 476, y + 62), (432, y + 46), [("mt", 16, 1, self.ACC, self.DIMC)], "la")
        self.label((496, y), "BPM")
        self.lcd((490, y + 14, 573, y + 58), (572, y + 54), "bpm", 38, "888", anchor="rs")
        R.patch(lambda: self.ghost((574, y + 54), ".8", 26))
        self.num((573, y + 26, 618, y + 58), (574, y + 54), [("bpm2", 26, 7, self.WHITE, None)])
        self.key("sync", (626, y + 2, 704, y + 60))
        self.key("master", (710, y + 2, 788, y + 60))
        self.key("quantize", (10, 408, 72, 434), "QUANT", 11, self.WARN)
        self.key("slip", (10, 438, 72, 464), None, 11)
        c = {"bg": self.GL, "panel": self.GL, "low": self.MID, "mid": self.MID, "high": self.MID,
             "dim": self.LAB, "head": self.ACC}
        R.rec.append({"kind": "overview", "box": (82, 416, 786, 466), "tile": False, "c": c, "style": 1,
                      "pcols": [self.LOW] * 3})
        R.control("needle", (82, 416, 786, 466))
        return R


STYLES = {"club": Club, "retro": Retro, "minimal": Minimal}


class SpecStyle(Style):
    """PERFORM for a design made in the app: its colours, font and corners"""
    def __init__(self, spec):
        spec = S.clean(spec)
        c = {k: S._rgb(v) for k, v in spec["colors"].items()}
        self.FONT, self.RAD = spec["font"], min(spec["radius"], 12)
        self.BG = self.WBG = c["bg"]
        self.WHITE, self.LAB, self.ACC, self.WARN = c["text"], c["dim"], c["accent"], c["warn"]
        self.LOW, self.MID, self.HIGH = c["low"], c["mid"], c["high"]
        self.BARBG = self.MENU = c["panel"]
        self.NAVBG = self.PAD = S._mix(c["panel"], c["text"], 0.1)
        self.EDGE = self.FXEDGE = S._mix(c["panel"], c["text"], 0.3)
        self.TABOFF, self.TABON = self.NAVBG, c["accent"]
        lum = lambda v: v[0] * 3 + v[1] * 6 + v[2]         # noqa: E731
        self.INK = self.TABINK = (0, 0, 0) if lum(c["accent"]) > 1200 else (255, 255, 255)
        self.CHIP, self.CHIPINK = c["accent"], self.INK
        self.FXON, self.DIMC = c["accent"], S._mix(c["bg"], c["text"], 0.16)
        self.OFFINK = S._mix(c["panel"], c["text"], 0.45)
        self.METER = [c["low"], c["low"], c["mid"], c["high"], S._mix(c["bg"], c["text"], 0.13), c["text"]]
        self.MSTYLE = 2 if self.RAD >= 4 else 0
        w = next((b for b in spec.get("blocks", spec.get("items", [])) if b["type"] == "waveform"), None)
        if w:
            self.PLAYHEAD, self.WSTYLE = min(max(w["playhead"], 0.3), 0.7), w["style"]
        Style.__init__(self)


def compile_view(view, perf=False):
    """blob + picture of any screen: '3000', '1500x', 'club', 'retro',
    'minimal', a preset name of the editor ('studio'), or a design (dict)"""
    view, day = C.day_of(view)
    if day:
        with C.day_on(True):
            return compile_view(view, perf)
    view, cols = C.wave_of(view)
    if cols:
        with C.wave_on(cols):
            return compile_view(view, perf)
    if isinstance(view, str) and view in ("3000", "1500x"):
        return J.compile_view(view, perf)
    if isinstance(view, str) and view in STYLES:
        return STYLES[view]().compile(perf)
    spec = S.PRESETS[view] if isinstance(view, str) else view
    return SpecStyle(spec).compile(True) if perf else C.compile_spec(spec)


def layout(view, perf=False):
    """the recorded screen (.have = control spots, .rec) for tests"""
    if isinstance(view, str) and view in ("3000", "1500x"):
        return (J.build_3000 if view == "3000" else J.build_1500x)(perf)
    st = STYLES[view]() if isinstance(view, str) and view in STYLES else SpecStyle(S.PRESETS[view] if isinstance(view, str) else view)
    if not perf and isinstance(st, SpecStyle):
        R = J._Rec(Image.new("RGB", (8, 8)))
        spec = S.PRESETS[view] if isinstance(view, str) else view
        R.have, R.rec = S.controls_of(spec), C.record(spec)[2].rec
        return R
    return st.perform() if perf else st.main()


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    blob, img = compile_view(a[0], "--perform" in a)
    img.save(a[1])
    print(f"{a[0]}: {len(blob)} bytes")


if __name__ == "__main__":
    main()
