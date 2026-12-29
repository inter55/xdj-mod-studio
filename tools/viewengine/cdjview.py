#!/usr/bin/env python3
"""cdjview.py -- the CDJ-3000 / CDJ-1500X screen styles (tools/view_mockup.py,
the looks on the Look page) as a deck view-engine blob.

The still parts are drawn by view_mockup itself (with an empty track, so no
title, times or waveform), the places where values change are cleared, and
every live part is listed for the compiler with the font, size and colour
view_mockup uses: title, track length, BPM, key, remaining time, tempo,
MT, the waveform and the overview. The deck's own player number, track
number and tempo-range pictures are moved into the style's boxes.

The 700 has touch buttons a real CDJ does not show on screen; each style
gets them in spots that fit it (see the two layouts below), so every deck
control stays on the screen.

    .venv/bin/python tools/viewengine/cdjview.py 3000|1500x OUT.bin [--png BG.png]
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import compile as C            # noqa: E402
import screen_spec as S        # noqa: E402

V = S.V
W, H = 800, 480
MIN = 12            # no label under 12 px on the deck's 7-inch panel (user 2026-12-13:
LAB = (214, 216, 220)     # "a little hard to read"), and labels brighter than the mockup's
GRIDRED = (255, 56, 56)   # bar lines on the big waveform: V.RED was too dark there


def _f(size, weight):
    """the view_mockup font (League Spartan at its weight)"""
    return V.ui_font(max(size, V.MIN_PX) if V.DECK else size, weight)


def _asc(size, weight):
    return _f(size, weight).getmetrics()[0]


class _Rec:
    def __init__(self, img):
        self.img = img
        self.d = ImageDraw.Draw(img)
        self.rec = []
        self.have = {}

    def clear(self, r, col=None):
        """paint a box in the colour around it (its top-left corner)"""
        x0, y0, x1, y1 = (int(v) for v in r)
        if col is None:
            col = self.img.getpixel((max(x0, 0), max(y0, 0)))
        self.d.rectangle((x0, y0, x1, y1), fill=col)

    def text(self, box, xy, segs, anchor="ls"):
        """segs: [(source, size, weight, colour, warn colour or None)];
        anchor 'la'/'ma'/'ra' (top) is turned into a baseline"""
        x, y = xy
        if anchor[1] == "a":
            y += _asc(segs[0][1], segs[0][2])
            anchor = anchor[0] + "s"
        self.rec.append({"kind": "text", "box": tuple(int(v) for v in box), "xy": (float(x), float(y)),
                         "anchor": anchor, "segs": [(s, z, w, c, wc) for s, z, w, c, wc in segs]})

    def patch(self, draw):
        """draw() = part of the BPM / the beat rulers in the still picture:
        UTILITY > VINYL MIXING MODE paints it over"""
        self.rec.append(S.patch(self.img, draw))

    def stock(self, what, box):
        self.rec.append({"kind": "stock", "what": what, "box": tuple(int(v) for v in box)})
        self.have[what] = tuple(int(v) for v in box)

    def button(self, which, r, draw):
        """draw(d, rect, lit): the unlit look into the still picture, the lit
        look recorded as a picture the deck swaps in"""
        r = tuple(int(v) for v in r)
        if which in ("sync", "master"):
            self.patch(lambda: draw(self.d, r, False))
        else:
            draw(self.d, r, False)
        sub = Image.new("RGB", (r[2] - r[0] + 1, r[3] - r[1] + 1), (0, 0, 0))
        sub.paste(self.img.crop((r[0], r[1], r[2] + 1, r[3] + 1)), (0, 0))
        sd = ImageDraw.Draw(sub)
        draw(sd, (0, 0, r[2] - r[0], r[3] - r[1]), True)
        self.rec.append({"kind": "button", "which": which, "box": r, "lit": sub})
        self.have[which] = r

    def menu(self, burger, panel, items, bgcol, draw):
        """the 700-only buttons in a row that drops down from a menu icon:
        `burger` = the icon's touch rect, `panel` = the row's rect, items =
        [(control, rect)] inside it, draw(dd, rect, lit, control)"""
        px0, py0, px1, py1 = panel
        pim = Image.new("RGB", (px1 - px0 + 1, py1 - py0 + 1), bgcol)
        pd = ImageDraw.Draw(pim)
        pd.rectangle((0, 0, px1 - px0, py1 - py0), outline=V.EDGE)
        for k, r in items:
            rr = (r[0] - px0, r[1] - py0, r[2] - px0, r[3] - py0)
            draw(pd, rr, False, k)
            sub = pim.crop((rr[0], rr[1], rr[2] + 1, rr[3] + 1))
            draw(ImageDraw.Draw(sub), (0, 0, rr[2] - rr[0], rr[3] - rr[1]), True, k)
            self.rec.append({"kind": "button", "which": k, "box": tuple(r), "lit": sub})
            self.have[k] = tuple(r)
        self.rec.append({"kind": "menu", "burger": tuple(burger), "panel": tuple(panel),
                         "img": pim, "items": [k for k, _ in items]})

    def control(self, which, r):
        """a deck control whose look the style already draws (no lit picture)"""
        self.have[which] = tuple(int(v) for v in r)


# ----------------------------------------------------- PERFORM tabs + pads --
TABS = ("HOT CUE", "BEAT LOOP", "BEAT JUMP", "KEY SHIFT", "STEMS", "TOUCH FX", "BUILD UP")
K_TAB, K_CUE, K_CUEPG, K_STOCK, K_JUMP, K_JUMPPG, K_KEY, K_STEM, \
    K_FXPAD, K_FX, K_FXON, K_FXHOLD, K_FXDEPTH, K_BU, K_BULEN, K_BUGO, K_BUNUM, K_BURAMP, \
    K_FXSAVE, K_FXPRE, K_FXOUT = range(1, 22)


class Skin:
    """how a screen's pads, tabs and menu rows look (PERFORM + menu)"""
    WHITE, BG, LAB = V.WHITE, (0, 0, 0), LAB
    ACC = V.ORANGE                       # pressed pads, jump arrows, sliders
    TABON, TABOFF, TABINK = (30, 110, 235), (58, 60, 64), V.WHITE
    PAD, EDGE, OFFINK = (49, 49, 57), (118, 120, 126), (118, 120, 126)
    PADHI = None                         # a lighter line along the pad's top
    INK = (0, 0, 0)                      # text on a lit pad
    FXON = (30, 110, 235)
    FXEDGE = (118, 120, 126)
    RAD = 7
    TOP = 51                             # bottom of the top bar
    BAR = False                          # underline the open tab
    MENU = (28, 30, 34)

    def B(self, z):
        return V.ui_font(z, 500)

    W = 500                              # weight of live pad texts
    # BUILD UP's meter: colours from low to full (4 steps), then unlit and the drop's flash;
    # style 0 plain blocks, 1 LCD segments, 2 rounded blocks, 3 thin bars
    METER = [(30, 110, 235), (30, 110, 235), (255, 128, 24), (240, 44, 36), (34, 37, 44), (255, 255, 255)]
    MSTYLE = 2
    SHORTFX = False                      # the preset pads' names in four letters (wide lettering)

    def display(self, dd, q, edge=None):
        """the black box live things are drawn in (TOUCH FX pad, BUILD UP)"""
        self.box(dd, q, (0, 0, 0), edge or self.EDGE, self.RAD)

    def shown(self):
        """colours of text and labels inside display()"""
        return self.WHITE, self.LAB

    def bignum(self, h):
        """BUILD UP's count: (size, weight) for a box this high"""
        z = max(34, min(76, int(h * .52)))
        while self.B(z).getlength("DROP") > 168:            # must hold the word too
            z -= 1
        return z, self.W

    def text(self, dd, xy, s, f, fill, anchor="mm"):
        V.text(dd, xy, s, f, fill=fill, anchor=anchor)

    def box(self, dd, r, fill, outline, rad):
        if rad:
            V.rbox(dd, r, fill=fill, outline=outline, rad=rad)
        else:
            dd.rectangle(r, fill=fill, outline=outline)

    def face(self, dd, r, st, on=None, alt=(120, 30, 30)):
        """a pad: st 0 normal, 1 pressed / on, 2 alternative"""
        fill = self.PAD if st == 0 else (on or self.ACC) if st == 1 else alt
        self.box(dd, r, fill, self.EDGE if st == 0 or not self.RAD else None, self.RAD)
        if st == 0 and self.PADHI:
            dd.line((r[0] + 1, r[1] + 1, r[2] - 1, r[1] + 1), fill=self.PADHI)

    def tab(self, dd, r, st):
        self.box(dd, r, self.TABON if st else self.TABOFF, None, min(self.RAD, 5))
        if self.BAR and st:
            dd.rectangle((r[0], r[3] - 2, r[2], r[3]), fill=self.WHITE)


class Skin3000(Skin):
    TABON, TABOFF, TABINK = (150, 153, 160), (41, 40, 49), (0, 0, 0)
    PADHI, RAD, TOP, BAR = (74, 77, 84), 0, 61, True
    MSTYLE = 0
    FXON, FXEDGE = (226, 110, 40), (30, 110, 235)


def _panel(R, sk, ty0, ty1, py0, py1):
    """the PERFORM design's tabs (rows ty0..ty1) and pads (py0..py1). Stock
    spots = where the pads / hot cue / Touch FX mods and the firmware
    expect the touch (tools/perform_pads.py, zone table)."""
    import perform_pads as P
    WHITE, BG, LAB, INK = sk.WHITE, sk.BG, sk.LAB, sk.INK
    B, face, Wt = sk.B, sk.face, sk.W
    n_item = [0]
    R.panel_bg = BG

    def item(tab, k, idx, r, stock, draw, states=2):
        x0, y0, x1, y1 = r
        pics = []
        for st in range(states):
            im = Image.new("RGB", (x1 - x0 + 1, y1 - y0 + 1), BG)
            draw(ImageDraw.Draw(im), (0, 0, x1 - x0, y1 - y0), st)
            pics.append(im)
        R.rec.append({"kind": "item", "tab": tab, "k": k, "idx": idx, "box": r,
                      "stock": stock, "pics": pics})
        n_item[0] += 1
        return n_item[0]

    def txt(it, r, xy, segs, anchor):
        R.text(r, xy, segs, anchor)
        R.rec[-1]["item"] = it

    def mid(dd, r, s, size=16, col=WHITE, dy=0):
        sk.text(dd, ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2 + dy), s, B(size), col)

    def lab(s, size=15, **kw):
        def f(dd, r, st):
            face(dd, r, st, **kw)
            col = INK if st == 1 and not kw else WHITE
            for i, ln in enumerate(s.split("|")):
                mid(dd, r, ln, size, col, dy=(i - (s.count("|")) / 2) * (size + 4))
        return f

    # tabs
    gap, x0, x1 = 5, 6, 794
    tw = (x1 - x0 - (len(TABS) - 1) * gap) / len(TABS)
    tabs_y = (P.TAB_Y[0], 0, P.TAB_Y[1], P.TAB_Y[2], P.TAB_Y[3], 292, 217)
    for i, name in enumerate(TABS):
        a = int(round(x0 + i * (tw + gap)))

        def tab(dd, r, st, name=name):
            sk.tab(dd, r, st)
            mid(dd, r, name, 14, sk.TABINK if st else WHITE)
        item(0, K_TAB, i + 1, (a, ty0, int(a + tw), ty1), (60, tabs_y[i] + 6, 4, 2), tab)
    R.rec.append({"kind": "padrow", "box": (0, py0 - 3, 800, py1 + 4), "top": sk.TOP})
    cy = (py0 + py1) // 2
    hot, bj = (60, P.TAB_Y[0] + 6, 4, 2), (60, P.TAB_Y[1] + 6, 4, 2)

    # 1 HOT CUE: three cues, the page (A-C / D-F / G-H), REC, CALL
    for i, sx in enumerate((116, 231, 345)):
        r = (6 + i * 172, py0, 6 + i * 172 + 166, py1)
        it = item(1, K_CUE, i, r, (sx, 232, 99, 63), lambda dd, q, st: face(dd, q, st, alt=(170, 30, 35)), 3)
        txt(it, r, (r[0] + 14, cy + 4), [(f"cl{i}", 26, Wt, WHITE, None)], "lm")
        txt(it, r, (r[2] - 12, cy + 5), [(f"ct{i}", 16, Wt, LAB, None)], "rm")

    def pager(dd, r, st):
        face(dd, r, st)
        c = INK if st else LAB
        yy = r[3] - 14
        for k in (-1, 1):
            xx = (r[0] + r[2]) / 2 + k * 12
            dd.polygon([(xx + k * 7, yy), (xx, yy - 6), (xx, yy + 6)], fill=c)
    r = (522, py0, 612, py1)
    it = item(1, K_CUEPG, 0, r, hot, pager)
    txt(it, r, ((r[0] + r[2]) // 2, cy - 7), [("cpage", 18, Wt, WHITE, None)], "mm")
    red = (205, 45, 45)
    item(1, K_STOCK, 0, (620, py0, 704, py1), (460, 232, 78, 63), lab("REC", 17, on=red))
    item(1, K_STOCK, 1, (710, py0, 794, py1), (538, 232, 78, 63), lab("CALL", 17))

    # 2 BEAT LOOP: the stock loop sizes, REV, memory cues
    for i, s in enumerate(("1/2", "1", "2", "4", "8", "16")):
        item(2, K_STOCK, 2 + i, (6 + i * 82, py0, 82 + i * 82, py1), (116 + 84 * i, 154, 78, 53), lab(s, 20))
    item(2, K_STOCK, 8, (506, py0, 574, py1), (18, 76, 68, 53), lab("REV", 15))
    item(2, K_STOCK, 9, (580, py0, 660, py1), (715, 232, 67, 53), lab("MEMORY", 14))

    def arrow(left):
        def f(dd, q, st):
            if st == 2:                     # a loop is playing: the deck halves / doubles it
                face(dd, q, 0)
                mid(dd, q, "1/2X" if left else "2X", 17)
                return
            face(dd, q, st)
            c = INK if st else WHITE
            mid(dd, q, "CALL", 13, c, dy=-12)
            _tri(dd, (q[0] + 8, (q[1] + q[3]) / 2, q[2] - 8, q[3] - 6), left, c)
        return f
    item(2, K_STOCK, 10, (666, py0, 727, py1), (642, 154, 70, 53), arrow(True), 3)
    item(2, K_STOCK, 11, (733, py0, 794, py1), (712, 154, 70, 53), arrow(False), 3)

    # 3 BEAT JUMP: back / forward pairs, the page (1-2-4 / 4-8-16 / 16-32-64)
    def jump(fwd):
        def f(dd, q, st):
            face(dd, q, st)
            c = INK if st else sk.ACC
            mx, yy = (q[0] + q[2]) / 2, q[3] - 14
            for k in (-5, 5):
                s = 1 if fwd else -1
                dd.polygon([(mx + k + s * 5, yy), (mx + k - s * 4, yy - 6), (mx + k - s * 4, yy + 6)], fill=c)
        return f
    for i, (sx, sw) in enumerate(P.ITEMS[:6]):
        a = 6 + (i // 2) * 236 + (i % 2) * 113
        r = (a, py0, a + 109, py1)
        it = item(3, K_JUMP, i, r, (sx, 232, sw, 63), jump(i % 2 == 1))
        txt(it, r, ((r[0] + r[2]) // 2, cy - 7), [(f"js{i}", 22, Wt, WHITE, None)], "mm")
    item(3, K_JUMPPG, 0, (714, py0, 794, py1), bj, lab("SIZE", 14))

    # 4 KEY SHIFT
    ks = [(6, py0, 226, py1), (236, py0, 564, py1), (574, py0, 794, py1)]
    st_ = (P.KSL, P.KSM, P.KSR)
    for i, r in enumerate(ks):
        def key(dd, q, st, i=i):
            face(dd, q, st)
            if i != 1:
                c = INK if st else WHITE
                xx = q[0] + 26 if i == 0 else q[2] - 26
                s = -1 if i == 0 else 1
                yy = (q[1] + q[3]) / 2
                dd.polygon([(xx + s * 9, yy), (xx - s * 6, yy - 11), (xx - s * 6, yy + 11)], fill=c)
        it = item(4, K_KEY, i, r, st_[i], key)
        mx = (r[0] + r[2]) // 2
        if i == 1:
            txt(it, r, (mx - 40, cy - 7), [("km", 26, Wt, WHITE, None)], "mm")
            txt(it, r, (mx + 40, cy - 7), [("koff", 26, Wt, sk.ACC, None)], "mm")
            txt(it, r, (mx, py1 - 11), [("khint", 12, Wt, LAB, None)], "mm")
        else:
            txt(it, r, (mx, cy), [("kl" if i == 0 else "kr", 22, Wt, WHITE, None)], "mm")

    # 5 STEMS: lit = playing, dark = muted
    sc = ((230, 80, 120), (240, 150, 40), (60, 140, 240), (110, 190, 90))
    for i, s in enumerate(("VOCALS", "DRUMS", "BASS", "OTHER")):
        r = (6 + i * 198, py0, 6 + i * 198 + 194, py1)

        def stem(dd, q, st, s=s, c=sc[i]):
            face(dd, q, 0)
            if st == 0:
                dd.rectangle((q[0] + 5, q[1] + 5, q[2] - 5, q[1] + 10), fill=c)
                mid(dd, q, s, 17, dy=3)
            else:
                x = sk.OFFINK
                mid(dd, q, s, 17, x, dy=-8)
                if st == 1:
                    dd.rectangle(((q[0] + q[2]) // 2 - 28, q[3] - 24, (q[0] + q[2]) // 2 + 28, q[3] - 7),
                                 fill=(200, 60, 45))
                    sk.text(dd, ((q[0] + q[2]) / 2, q[3] - 15), "MUTED", B(12), WHITE)
                else:
                    sk.text(dd, ((q[0] + q[2]) / 2, q[3] - 15), "NO STEMS FILE", B(12), x)
        item(5, K_STEM, i, r, (P.STEMS5[i][0], 232, P.STEMS5[i][1], 63), stem, 3)

    # 6 TOUCH FX: the XY pad takes the waveform's place, effects beside it,
    # DEPTH / FX ON / HOLD in the pad row (stock spots: tools/touchfx/tfx.c)
    top = sk.TOP
    r = (6, top + 5, 616, ty0 - 7)

    def xy(dd, q, st):
        sk.display(dd, q, sk.FXEDGE)
    SW, SL = sk.shown()
    it = item(6, K_FXPAD, 0, r, (116, 70, 500, 226), xy)
    mx = (r[0] + r[2]) // 2
    txt(it, (r[0] + 8, r[1] + 5, r[0] + 150, r[1] + 28), (r[0] + 12, r[1] + 16), [("fxname", 18, Wt, SW, None)], "lm")
    txt(it, (r[2] - 150, r[1] + 7, r[2] - 8, r[1] + 26), (r[2] - 12, r[1] + 16), [("fxy", 13, Wt, SL, None)], "rm")
    txt(it, (r[2] - 150, r[3] - 22, r[2] - 8, r[3] - 4), (r[2] - 12, r[3] - 13), [("fxx", 13, Wt, SL, None)], "rm")
    txt(it, (mx - 160, (r[1] + r[3]) // 2 - 13, mx + 160, (r[1] + r[3]) // 2 + 13), (mx, (r[1] + r[3]) // 2), [("fxst", 17, Wt, SL, None)], "mm")
    gh = (r[3] - r[1] - 3 * 6) / 4

    def eff(s):
        def f(dd, q, st):
            face(dd, q, 1 if st == 1 else 0, on=sk.FXON)
            mid(dd, q, s, 14, sk.OFFINK if st == 2 else WHITE)
        return f
    for i, s in enumerate(("FILTER", "CRUSH", "GATE", "ECHO", "FLANGER", "PITCH", "ROLL", "REVERB")):
        a, b = 624 + (i & 1) * 88, int(round(r[1] + (i >> 1) * (gh + 6)))
        item(6, K_FX, i, (a, b, a + 82, int(b + gh)), (642 + (i & 1) * 72 + 10, 88 + (i >> 1) * 34 + 8, 40, 12), eff(s), 3)

    def depth(dd, q, st):
        face(dd, q, 0)
        sk.text(dd, (q[0] + 12, q[1] + 16), "DEPTH", B(14), WHITE, "lm")
        dd.rectangle((12, q[3] - 25, q[2] - 12, q[3] - 9), fill=(0, 0, 0), outline=sk.EDGE)
    r = (6, py0, 196, py1)
    it = item(6, K_FXDEPTH, 0, r, (42, 90, 32, 106), depth)
    txt(it, r, (r[2] - 12, py0 + 17), [("fxdepth", 15, Wt, WHITE, None)], "rm")
    # SAVE, the four presets, ECHO OUT (tools/touchfx/ps.c)
    item(6, K_FXSAVE, 0, (202, py0, 258, py1), (126, 262, 40, 24), lab("SAVE", 14, on=red))
    for i in range(4):
        r = (264 + i * 70, py0, 264 + i * 70 + 65, py1)

        def pre(dd, q, st, i=i):
            face(dd, q, 0)                      # held: a thick frame, so the name under the number stays readable
            if st:
                for k in range(3):
                    dd.rectangle((q[0] + k, q[1] + k, q[2] - k, q[3] - k), outline=sk.FXON)
            mid(dd, q, str(i + 1), 19, WHITE, dy=-9)
        it = item(6, K_FXPRE, i, r, (180 + 81 * i + 20, 262, 40, 24), pre)
        txt(it, (r[0] + 2, py1 - 24, r[2] - 2, py1 - 5), ((r[0] + r[2]) // 2, py1 - 14), [(f"fx{'s' if sk.SHORTFX else 'p'}{i}", 12, Wt, LAB, None)], "mm")

    def out(dd, q, st):                         # 2 = nothing plays (or no engine)
        face(dd, q, 1 if st == 1 else 0, on=red)
        mid(dd, q, "ECHO", 16, sk.OFFINK if st == 2 else WHITE, dy=-9)
        mid(dd, q, "OUT", 16, sk.OFFINK if st == 2 else WHITE, dy=9)
    item(6, K_FXOUT, 0, (546, py0, 622, py1), (520, 262, 80, 24), out, 3)
    item(6, K_FXON, 0, (628, py0, 708, py1), (652, 250, 40, 24), lab("FX ON", 16, on=red))
    item(6, K_FXHOLD, 0, (714, py0, 794, py1), (724, 250, 40, 24), lab("HOLD", 16, on=red))

    # 7 BUILD UP (tools/touchfx/bu.c): the count and the ramp take the waveform's
    # place, the builds, the length in bars and START the pad row
    num = (6, top + 5, 196, ty0 - 7)
    h = num[3] - num[1]

    def plain(dd, q, st):
        sk.display(dd, q)
    it = item(7, K_BUNUM, 0, num, (62, 120, 2, 2), plain)
    mx, my = (num[0] + num[2]) // 2, num[1] + int(h * .43)
    big, bw = sk.bignum(h)
    txt(it, (num[0] + 6, my - big // 2 - 4, num[2] - 6, my + big // 2 + 2), (mx, my), [("bunum", big, bw, SW, None)], "mm")
    txt(it, (num[0] + 6, num[3] - 28, num[2] - 6, num[3] - 6), (mx, num[3] - 16), [("bulab", 14, Wt, SL, None)], "mm")
    r = (202, num[1], 794, num[3])
    it = item(7, K_BURAMP, 0, r, (300, 150, 2, 2), plain)
    next(q for q in reversed(R.rec) if q["kind"] == "item")["meter"] = (sk.METER, sk.MSTYLE)
    txt(it, (r[0] + 10, r[1] + 6, r[0] + 130, r[1] + 28), (r[0] + 14, r[1] + 17), [("buname", 18, Wt, SW, None)], "lm")
    txt(it, (r[0] + 10, r[1] + 29, r[0] + 286, r[1] + 46), (r[0] + 14, r[1] + 37), [("budesc", 12, Wt, SL, None)], "lm")
    for i, s in enumerate(("SWEEP", "ROLL", "RISER", "CHOP", "ECHO", "WASH")):
        item(7, K_BU, i, (6 + 78 * i, py0, 80 + 78 * i, py1), (116 + 84 * i + 10, 242, 60, 43), lab(s, 15, on=sk.FXON))

    def bars(s):
        def f(dd, q, st):
            face(dd, q, st, on=sk.FXON)
            mid(dd, q, s, 18, dy=-6)
            sk.text(dd, ((q[0] + q[2]) / 2, q[3] - 13), "BARS", B(10), LAB if not st else WHITE)
        return f
    for i, s in enumerate(("2", "4", "8", "16")):
        item(7, K_BULEN, i, (480 + 46 * i, py0, 522 + 46 * i, py1), (642 + (i & 1) * 72 + 10, 88 + (i >> 1) * 34 + 8, 40, 12), bars(s))

    def go(dd, q, st):                          # 0 nothing playing, 1 START, 2 STOP
        face(dd, q, 0 if st == 0 else 1, on=(24, 150, 74) if st == 1 else (205, 40, 40))
        mid(dd, q, "STOP" if st == 2 else "START", 20, sk.OFFINK if st == 0 else (255, 255, 255))
    item(7, K_BUGO, 0, (668, py0, 794, py1), (662, 200, 100, 60), go, 3)


def _menu_list(x0, y0, w, rh, names):
    """CDJ-style drop-down list under the menu icon: one row per item"""
    items = [(k, (x0 + 1, y0 + 1 + i * rh, x0 + w - 1, y0 + (i + 1) * rh)) for i, k in enumerate(names)]
    return items, (x0, y0, x0 + w, y0 + 1 + len(names) * rh)


def _menu_row(dd, r, lit, k):
    """a list row: name on the left, thin line under it; lit = orange name
    and an orange dot on the right (the function is on)"""
    dd.rectangle(r, fill=(28, 30, 34))
    dd.line((r[0] + 8, r[3], r[2] - 8, r[3]), fill=(52, 55, 60))
    col = V.ORANGE if lit else V.WHITE
    cy = (r[1] + r[3]) / 2
    lab = {"call <": "CALL / 1/2X", "call >": "CALL / 2X", "vinyl brake": "VINYL BRAKE"}.get(k, k.upper())
    V.text(dd, (r[0] + 14, cy), lab, V.font(12), fill=col, anchor="lm")
    if k in ("call <", "call >"):
        tx = r[0] + 14 + V.text_width(dd, lab, V.font(12)) + 14
        _tri(dd, (tx - 8, cy - 9, tx + 8, cy + 9), k == "call <", col)
    if lit:
        dd.ellipse((r[2] - 20, cy - 4, r[2] - 12, cy + 4), fill=V.ORANGE)


def _note(d, cx, cy, z, col=(150, 152, 158)):
    """a music note (no cover picture)"""
    a = z / 24
    d.ellipse((cx - 7 * a, cy + 3 * a, cx, cy + 9 * a), fill=col)
    d.rectangle((cx - 2 * a, cy - 9 * a, cx, cy + 6 * a), fill=col)
    d.polygon([(cx, cy - 9 * a), (cx + 7 * a, cy - 4 * a), (cx + 7 * a, cy), (cx, cy - 5 * a)], fill=col)


def _blank_track():
    w7 = np.zeros((150 * 60, 3))
    w6 = np.zeros((1200, 3))
    return w7, w6


def _still(view):
    """the mockup with nothing live in it and every small label readable"""
    font0, dim0 = V.font, V.DIM
    V.font = lambda size, bold=False, light=False: font0(max(size, MIN), bold or size < 13,
                                                          light and size >= 16)
    V.DIM = LAB
    try:
        return _still0(view)
    finally:
        V.font, V.DIM = font0, dim0


def _still0(view):
    w7, w6 = _blank_track()
    keep = V.TRACK_PATH[0]
    V.TRACK_PATH[0] = None                 # plain cover tile (the deck has no cover picture)
    try:
        V.set_track(w7 + 1, w6 + 1)
        img = V.render(view, w7, w6, [], {}, "", "", 0.0, 0.0, "", "stock")
    finally:
        V.TRACK_PATH[0] = keep
    return img.convert("RGB")


def _tri(d, r, left, fill):
    cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
    a = max(4, min(r[2] - r[0], r[3] - r[1]) // 4)
    pts = ([(cx + a * 0.6, cy - a), (cx + a * 0.6, cy + a), (cx - a * 0.8, cy)] if left
           else [(cx - a * 0.6, cy - a), (cx - a * 0.6, cy + a), (cx + a * 0.8, cy)])
    d.polygon(pts, fill=fill)


# --------------------------------------------------------------- CDJ-3000 --
def build_3000(perf=False):
    img = _still("3000")
    R = _Rec(img)
    d = R.d
    PANEL, BG, WHITE, DIM = V.PANEL, V.BG, V.WHITE, V.DIM
    ORANGE, RED, TAB, EDGE = V.ORANGE, V.RED, V.TAB, V.EDGE
    B = lambda z: V.ui_font(z, 500)                # label font          # noqa: E731
    # top bar
    R.clear((116, 2, 430, 58), PANEL)
    R.rec.append({"kind": "cover", "box": (64, 6, 112, 54)})
    R.clear((64, 6, 112, 54), PANEL)
    d.rectangle((64, 6, 111, 53), fill=(60, 62, 66))
    _note(d, 88, 30, 24)
    R.text((118, 3, 398, 31), (120, 6), [("title", 21, 400, WHITE, None)], "la")
    f17 = _f(17, 400)
    x = 121
    R.text((x - 2, 32, x + 56, 56), (x, 34), [("len", 17, 400, WHITE, None)], "la")
    x += f17.getlength("07:35    ")
    R.text((int(x) - 2, 32, int(x + f17.getlength("128.0    ")) - 2, 56), (x, 34), [("bpm", 17, 400, WHITE, None),
                                                           ("bpm2", 17, 400, WHITE, None)], "la")
    x += f17.getlength("128.0    ")
    R.text((int(x) - 2, 32, 398, 56), (x, 34), [("key", 17, 400, WHITE, None), ("keyfrom", 14, 400, LAB, None)], "la")
    tw, gap, right = 66, 5, 792
    xf = right - 5 * tw - 4 * gap
    for i, k in enumerate(("browse", "tag list", "info", "menu", "perform")):
        R.control(k, (xf + i * (tw + gap), 2, xf + i * (tw + gap) + tw, 58))
    R.control("usb", (0, 0, 60, 60))
    # waveform (the engine draws it; the phase rows above stay as drawn)
    R.clear((0, 120, 799, 294), BG)
    R.clear((700, 292, 799, 312), BG)                # ZOOM / GRID: no such thing on the 700
    R.clear((0, 0, 14, 15), V.BLUE)                  # corner player tag: the mockup's "2"
    # phase rows: orange = the linked deck (number + tempo), blue = this deck
    # (bars.beat to the next hot cue, like the CDJ; --.- with none ahead)
    R.clear((60, 72, 631, 120), BG)
    R.patch(lambda: d.rectangle((62, 76, 78, 94), fill=ORANGE))
    R.text((62, 76, 78, 94), (70, 85), [("peer", 14, 500, BG, None)], "mm")
    R.text((84, 76, 132, 95), (84, 85), [("peerbpm", 15, 500, ORANGE, None)], "lm")
    R.patch(lambda: V.text(d, (134, 86), "BPM", B(MIN), fill=ORANGE, anchor="lm"))
    R.text((84, 98, 132, 117), (84, 108), [("cuebars", 15, 500, (90, 160, 255), None)], "lm")
    R.text((166, 98, 206, 117), (167, 108), [("cuetime", 15, 500, (90, 160, 255), None)], "lm")    # the same in m:ss
    V.text(d, (134, 109), "Bars", B(MIN), fill=(90, 160, 255), anchor="lm")
    mx = 420 if os.environ.get("XDJ_METER") == "stock" else 218      # like the original: "now" in the middle
    R.patch(lambda: d.line((mx, 74, mx, 118), fill=WHITE, width=2))
    R.rec.append({"kind": "ruler", "box": (208, 78, 631, 92), "line": 87, "play": mx, "step": 28,
                  "down": False, "master": True, "c": ORANGE, "tick": LAB, "bar": RED})
    R.rec.append({"kind": "ruler", "box": (208, 104, 631, 118), "line": 106, "play": mx, "step": 28,
                  "down": True, "c": (90, 160, 255), "tick": LAB, "bar": RED})
    wy0, wy1 = (124, 218) if perf else (142, 268)     # the big waveform (shorter over the pads)
    R.clear((0, 121, 800, 316), BG)
    d.line((218, wy0 - 4, 218, wy1 + 2), fill=WHITE, width=2)
    if not perf:
        d.line((218, 135, 218, 285), fill=WHITE, width=2)
        d.polygon([(213, 292), (223, 292), (218, 285)], fill=ORANGE)
    wc = {"bg": BG, "low": V.LOW, "mid": V.MID, "high": V.HIGH, "dim": DIM,
          "text": GRIDRED, "accent": BG}
    # same maths as view_mockup.draw: centre y 205, half 50, 1.5 entries/px
    R.rec.append({"kind": "waveform", "box": (0, wy0, 800, wy1), "playhead": 218 / 800,
                  "zoom": 2, "style": "bands", "played": 1.0, "c": wc, "ppx": 1.5,
                  "size": 50 / 59, "exact": True})
    # the 700-only buttons: a menu icon in the top bar drops down a row of
    # tabs over the phase rows (the mockup itself is left as it is)
    for k in range(3):
        d.line((406, 22 + k * 7, 428, 22 + k * 7), fill=WHITE, width=2)

    row = ("vinyl brake", "memory", "call <", "call >", "rekordbox", "link")
    if perf:                                        # memory / call are pads there
        row = ("vinyl brake", "rekordbox", "link")
        _panel(R, Skin3000(), 224, 250, 256, 312)
    items, panel = _menu_list(398, 60, 210, 32, row)
    R.menu((398, 4, 438, 56), panel, items, (28, 30, 34), _menu_row)
    # info row
    R.clear((0, 316, 800, 387), BG)
    d.rectangle((12, 323, 67, 381), outline=WHITE)
    V.text(d, (40, 327), "PLAYER", B(MIN), fill=LAB, anchor="ma")
    R.text((14, 344, 66, 380), (40, 375), [("player", 34, 400, WHITE, None)], "ms")
    R.have["player"] = (12, 323, 67, 381)
    V.text(d, (102, 327), "TRACK", B(MIN), fill=LAB, anchor="ma")
    R.text((72, 344, 132, 380), (102, 375), [("trackno", 34, 400, WHITE, None)], "ms")
    R.have["track"] = (72, 323, 132, 381)

    def wide(label):                                # SYNC / SLIP where the mockup had CDJ-only
        def f(dd, r, lit):                          # A.HOT CUE / AUTO CUE (the 700 has neither)
            dd.rectangle(r, fill=WHITE if lit else BG, outline=WHITE)
            V.text(dd, ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2), label, B(14),
                   fill=BG if lit else WHITE, anchor="mm")
        return f
    R.button("sync", (150, 323, 238, 350), wide("SYNC"))
    R.button("slip", (150, 354, 238, 381), wide("SLIP"))
    V.text(d, (277, 325), "REMAIN", B(MIN + 1), fill=LAB)
    V.text(d, (500, 325), "TEMPO", B(MIN + 1), fill=LAB)
    R.patch(lambda: d.rectangle((670, 324, 792, 382), outline=ORANGE))
    R.patch(lambda: V.text(d, (677, 328), "BPM", B(MIN + 1), fill=ORANGE))
    R.clear((268, 336, 444, 384), BG)
    R.text((338, 322, 400, 338), (340, 325), [("loop", MIN + 1, 500, ORANGE, None)], "la")
    R.text((268, 336, 444, 384), (273, 377), [("time", 46, 300, WHITE, RED),
                                              ("ms3", 24, 300, WHITE, RED)], "ls")
    R.control("time", (268, 322, 414, 384))
    d.rectangle((582, 322, 640, 343), fill=WHITE)
    R.text((583, 323, 640, 343), (611, 333), [("range", 16, 500, BG, None)], "mm")
    R.control("range", (582, 322, 640, 343))
    R.clear((500, 344, 631, 384), BG)
    R.text((500, 344, 631, 384), (630, 377), [("tempo", 32, 400, WHITE, None)], "rs")
    V.text(d, (633, 377), "%", B(14), fill=WHITE, anchor="ls")
    R.clear((672, 340, 790, 381), BG)
    R.text((672, 344, 790, 381), (764, 377), [("bpm", 40, 300, ORANGE, None),
                                              ("bpm2", 22, 300, ORANGE, None)], "ps")

    def master(dd, r, lit):
        dd.rectangle(r, fill=ORANGE if lit else BG, outline=ORANGE)
        V.text(dd, ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2 + 1), "MASTER", B(MIN),
               fill=BG if lit else ORANGE, anchor="mm")
    R.button("master", (728, 327, 789, 343), master)
    # bottom row

    def quant(dd, r, lit):
        col = RED if lit else EDGE
        dd.rectangle(r, fill=BG, outline=col)
        V.text(dd, ((r[0] + r[2]) / 2, r[1] + 4), "QUANTIZE", B(MIN),
               fill=RED if lit else LAB, anchor="ma")
        V.text(dd, ((r[0] + r[2]) / 2, r[1] + 32), "ON" if lit else "OFF", B(17),
               fill=RED if lit else LAB, anchor="mm")
    R.clear((0, 386, 71, 479), BG)
    R.button("quantize", (9, 396, 70, 442), quant)
    R.clear((70, 386, 711, 472), BG)
    # same maths as view_mockup.draw: x 80..700, bottom y 444, height 40
    oc = {"bg": BG, "panel": BG, "low": V.LOW, "mid": V.MID, "high": V.HIGH, "dim": DIM, "head": WHITE}
    lighter = [tuple(min(255, int(q * 0.6 + 90)) for q in col) for col in V.NOW]
    R.rec.append({"kind": "overview", "box": (80, 400, 700, 450), "tile": False, "c": oc,
                  "style": 1 | 2, "pcols": lighter})
    R.control("needle", (80, 400, 700, 450))
    R.clear((712, 388, 799, 479), BG)
    d.rectangle((732, 390, 790, 413), outline=(120, 122, 128))
    R.text((733, 391, 790, 413), (761, 402), [("mt", 16, 500, ORANGE, (120, 122, 128))], "mm")
    V.text(d, (790, 417), "KEY", B(MIN), fill=LAB, anchor="ra")
    # 2026-12-15 deck: the key's lowest rows hid under the deck's front edge
    R.text((712, 430, 794, 463), (790, 456), [("key", 26, 400, WHITE, None)], "rs")
    return R


# -------------------------------------------------------------- CDJ-1500X --
def build_1500x(perf=False):
    img = _still("1500x")
    R = _Rec(img)
    d = R.d
    BAR, BG, WHITE, DIM = (22, 23, 26), V.BG, V.WHITE, V.DIM
    ORANGE, RED, GREY, EDGE, BLUE = V.ORANGE, V.RED, V.GREYBTN, V.EDGE, V.X15_BLUE
    B = lambda z: V.ui_font(z, 500)                # label font          # noqa: E731
    OWN = (90, 160, 255)                           # this deck's row
    R.clear((56, 2, 380, 48), BAR)
    R.rec.append({"kind": "cover", "box": (59, 4, 102, 47)})
    d.rectangle((59, 4, 101, 46), fill=(60, 62, 66))
    _note(d, 80, 25, 22)
    R.text((108, 3, 380, 28), (110, 4), [("title", 20, 400, WHITE, None)], "la")
    R.text((108, 28, 160, 48), (110, 29), [("len", 16, 400, WHITE, None)], "la")
    V.text(d, (164, 29), "|", V.tfont(16), fill=DIM)
    R.text((176, 28, 226, 48), (178, 29), [("bpm", 16, 400, WHITE, None),
                                           ("bpm2", 16, 400, WHITE, None)], "la")
    R.patch(lambda: V.text(d, (232, 29), "|", V.tfont(16), fill=DIM))
    R.text((244, 28, 380, 48), (246, 29), [("key", 16, 400, WHITE, None), ("keyfrom", 13, 400, LAB, None)], "la")
    tw, gap, right = 60, 4, 700
    xf = right - 5 * tw - 4 * gap
    for i, k in enumerate(("browse", "tag list", "info", "menu", "perform")):
        R.control(k, (xf + i * (tw + gap), 6, xf + i * (tw + gap) + tw, 44))
    R.control("usb", (0, 0, 53, 50))
    R.clear((702, 2, 799, 48), BAR)
    for y in (17, 25, 33):                   # the menu icon, clear of the edge
        d.rectangle((767, y - 1, 785, y), fill=WHITE)
    R.clear((702, 6, 754, 44), BAR)          # clock digits -> the live clock (Mac time at install)
    R.text((706, 14, 755, 40), (753, 31), [("clock", 16, 400, WHITE, None)], "rs")
    # phase rows: orange = the linked deck (number + tempo), blue = this deck
    # (bars.beat to the next hot cue, like the CDJ; --.- with none ahead)
    R.clear((0, 52, 799, 104), BG)           # (the 1500X's on-screen BACK key: the 700 has a real one)
    R.patch(lambda: d.rectangle((62, 59, 78, 77), fill=ORANGE))
    R.text((62, 59, 78, 77), (70, 68), [("peer", 14, 500, BG, None)], "mm")
    R.text((86, 59, 138, 78), (86, 68), [("peerbpm", 16, 500, ORANGE, None)], "lm")
    R.patch(lambda: V.text(d, (142, 69), "BPM", B(MIN), fill=ORANGE, anchor="lm"))
    R.text((86, 80, 138, 99), (86, 90), [("cuebars", 16, 500, OWN, None)], "lm")
    R.text((178, 80, 224, 99), (180, 90), [("cuetime", 16, 500, OWN, None)], "lm")      # the same in m:ss
    V.text(d, (142, 91), "Bars", B(MIN), fill=OWN, anchor="lm")
    R.patch(lambda: d.line((400, 56, 400, 102), fill=WHITE))

    row = ("vinyl brake", "memory", "call <", "call >", "rekordbox", "link")
    if perf:
        row = ("vinyl brake", "rekordbox", "link")
    items, panel = _menu_list(580, 50, 210, 34, row)
    R.menu((757, 4, 797, 48), panel, items, (28, 30, 34), _menu_row)

    def gbtn(label, lines_=False, litcol=ORANGE, font=None):
        def f(dd, r, lit):
            V.rbox(dd, r, fill=litcol if lit else GREY, rad=4)
            c = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
            fn = font or V.font(9, True)
            if lines_:
                V.lines(dd, c, label, fn, fill=BG if lit else WHITE, gap=3)
            else:
                V.text(dd, c, label, fn, fill=BG if lit else WHITE, anchor="mm")
        return f
    # waveform
    R.clear((0, 106, 799, 330), BG)
    R.clear((720, 318, 799, 336), BG)        # ZOOM / GRID: no such thing on the 700
    R.clear((0, 0, 53, 14), (18, 50, 110))
    d.rectangle((21, 15, 31, 28), outline=WHITE)
    d.rectangle((23, 9, 29, 15), outline=WHITE)
    R.clear((0, 30, 53, 50), (18, 50, 110))
    V.text(d, (26, 39), "USB", B(13), fill=WHITE, anchor="mm")   # corner player tag: USB blue (the mockup's "2" is not this deck)
    # live beat ruler on the blue (own deck) row, ticks scroll past the playhead
    R.rec.append({"kind": "ruler", "box": (228, 60, 790, 74), "line": 69, "play": 400, "step": 48,
                  "down": False, "master": True, "c": ORANGE, "tick": LAB, "bar": RED})
    R.rec.append({"kind": "ruler", "box": (228, 86, 790, 100), "line": 88, "play": 400, "step": 48,
                  "down": True, "c": OWN, "tick": LAB, "bar": RED})
    wy0, wy1 = (108, 232) if perf else (120, 306)
    if perf:
        d.line((400, wy0 - 4, 400, wy1 + 1), fill=WHITE, width=2)
        _panel(R, Skin(), 238, 266, 272, 336)
    else:
        d.line((400, 112, 400, 306), fill=WHITE, width=2)
        d.polygon([(396, 310), (404, 310), (400, 303)], fill=ORANGE)
    wc = {"bg": BG, "low": V.LOW, "mid": V.MID, "high": V.HIGH, "dim": DIM,
          "text": GRIDRED, "accent": BG}
    # same maths as view_mockup.wave_strip: centre y 212, half 48, 1.2 entries/px
    R.rec.append({"kind": "waveform", "box": (0, wy0, 800, wy1), "playhead": 0.5,
                  "zoom": 2, "style": "stack", "played": 1.0, "c": wc, "ppx": 1.2,
                  "size": 48 / 89, "exact": True})
    # info row
    # (GATE CUE / SMART CUE / AUTO CUE are CDJ things the 700 can't do)
    R.clear((0, 340, 404, 399), BG)
    V.rbox(d, (10, 342, 71, 396), outline=EDGE, rad=4)
    V.text(d, (41, 346), "PLAYER", B(MIN), fill=LAB, anchor="ma")
    R.text((13, 361, 69, 394), (41, 390), [("player", 32, 400, WHITE, None)], "ms")
    R.have["player"] = (10, 342, 71, 396)
    V.text(d, (110, 346), "TRACK", B(MIN), fill=LAB, anchor="ma")
    R.text((74, 361, 146, 394), (110, 390), [("trackno", 32, 400, WHITE, None)], "ms")
    R.have["track"] = (74, 342, 146, 396)
    V.text(d, (250, 344), "REMAIN", B(MIN + 1), fill=LAB)
    R.text((312, 341, 372, 358), (314, 344), [("loop", MIN + 1, 500, ORANGE, None)], "la")
    R.text((246, 360, 402, 399), (248, 396), [("time", 42, 300, WHITE, RED),
                                              ("ms3", 20, 300, WHITE, RED)], "ls")
    R.control("time", (246, 348, 362, 398))
    R.clear((402, 342, 799, 398), BG)
    V.rbox(d, (405, 345, 597, 396), outline=EDGE, rad=4)
    V.text(d, (453, 348), "TEMPO", B(MIN + 1), fill=LAB, anchor="ma")
    V.text(d, (476, 389), "%", B(MIN), fill=WHITE, anchor="ls")
    R.text((407, 365, 475, 394), (475, 389), [("tempo", 22, 400, WHITE, None)], "rs")
    V.rbox(d, (500, 354, 545, 388), outline=WHITE, rad=4)
    R.text((502, 356, 544, 387), (523, 373), [("range", 17, 500, WHITE, None)], "mm")
    R.control("range", (500, 354, 545, 388))
    V.rbox(d, (549, 354, 593, 388), outline=(120, 122, 128), rad=4)
    R.text((551, 356, 592, 387), (571, 373), [("mt", 17, 500, ORANGE, (120, 122, 128))], "mm")
    R.patch(lambda: V.rbox(d, (602, 345, 790, 396), outline=EDGE, rad=4))
    R.patch(lambda: V.text(d, (640, 348), "BPM", B(MIN + 1), fill=LAB, anchor="ma"))
    R.text((604, 364, 675, 394), (654, 389), [("bpm", 30, 400, WHITE, None),
                                              ("bpm2", 18, 400, WHITE, None)], "ps")
    R.button("sync", (678, 353, 727, 388), gbtn("SYNC", font=B(14)))
    R.button("master", (731, 353, 787, 388), gbtn("MASTER", font=B(13)))
    # bottom row

    def q(dd, r, lit):
        V.rbox(dd, r, outline=ORANGE if lit else EDGE, fill=BG, rad=3)
        V.text(dd, ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2), "QUANTIZE", B(MIN),
               fill=ORANGE if lit else LAB, anchor="mm")
    R.clear((0, 400, 76, 479), BG)
    R.button("quantize", (10, 402, 75, 426), q)
    R.clear((0, 427, 72, 479), BG)              # BEAT LOOP 16 (a still picture) + the old SLIP spot
    R.button("slip", (10, 431, 75, 457), gbtn("SLIP", font=B(14)))
    R.clear((74, 402, 796, 478), BG)
    # same maths as view_mockup.draw_1500x: x 78..790, bottom y 451, height 24
    oc = {"bg": BG, "panel": BG, "low": V.LOW, "mid": V.MID, "high": V.HIGH, "dim": DIM, "head": WHITE}
    R.rec.append({"kind": "overview", "box": (86, 423, 788, 457), "tile": False, "c": oc,
                  "style": 1 | 4, "pcols": list(V.NOW)})
    R.control("needle", (86, 410, 788, 470))
    return R


def compile_view(view, perf=False):
    """the blob of one screen: the playing screen, or (perf) the PERFORM one"""
    R = build_3000(perf) if view == "3000" else build_1500x(perf)
    missing = [k for k in list(S.CONTROLS) + list(S.INDICATORS) if k not in R.have
               and not (perf and k in ("memory", "call <", "call >"))]
    assert not missing, missing
    spec = S.clean({"name": "cdj-" + view, "font": "spartan", "radius": 4, "caps": True,
                    "colors": {"bg": "#000000"}, "items": [{"type": "panel", "x": 0, "y": 0, "w": 8, "h": 8}]})
    p = S.Painter(spec, R.img)
    p.rec = R.rec
    return C.build(R.img, p, R.have, (0, 0, 0))


def main():
    a = sys.argv[1:]
    if len(a) < 2 or a[0] not in ("3000", "1500x"):
        sys.exit(__doc__)
    blob, img = compile_view(a[0])
    open(a[1], "wb").write(blob)
    if "--png" in a:
        img.save(a[a.index("--png") + 1])
    print(f"{a[1]}: {len(blob)} bytes")


if __name__ == "__main__":
    main()
