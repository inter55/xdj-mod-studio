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

    def stock(self, what, box):
        self.rec.append({"kind": "stock", "what": what, "box": tuple(int(v) for v in box)})
        self.have[what] = tuple(int(v) for v in box)

    def button(self, which, r, draw):
        """draw(d, rect, lit): the unlit look into the still picture, the lit
        look recorded as a picture the deck swaps in"""
        r = tuple(int(v) for v in r)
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
    lab = {"call <": "CALL", "call >": "CALL", "vinyl brake": "VINYL BRAKE"}.get(k, k.upper())
    V.text(dd, (r[0] + 14, cy), lab, V.font(12), fill=col, anchor="lm")
    if k in ("call <", "call >"):
        tx = r[0] + 14 + V.text_width(dd, lab, V.font(12)) + 14
        _tri(dd, (tx - 8, cy - 9, tx + 8, cy + 9), k == "call <", col)
    if lit:
        dd.ellipse((r[2] - 20, cy - 4, r[2] - 12, cy + 4), fill=V.ORANGE)


def _blank_track():
    w7 = np.zeros((150 * 60, 3))
    w6 = np.zeros((1200, 3))
    return w7, w6


def _still(view):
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
def build_3000():
    img = _still("3000")
    R = _Rec(img)
    d = R.d
    PANEL, BG, WHITE, DIM = V.PANEL, V.BG, V.WHITE, V.DIM
    ORANGE, RED, TAB, EDGE = V.ORANGE, V.RED, V.TAB, V.EDGE
    # top bar
    R.clear((116, 2, 430, 58), PANEL)
    d.text((116, 8), "♪", font=V.ImageFont.truetype(V.HN, 20), fill=WHITE)
    R.text((132, 3, 398, 31), (134, 6), [("title", 21, 400, WHITE, None)], "la")
    f17 = _f(17, 400)
    x = 135
    R.text((x - 2, 32, x + 60, 56), (x, 34), [("len", 17, 400, WHITE, None)], "la")
    x += f17.getlength("07:35    ")
    R.text((int(x) - 2, 32, int(x) + 62, 56), (x, 34), [("bpm", 17, 400, WHITE, None),
                                                           ("bpm2", 17, 400, WHITE, None)], "la")
    x += f17.getlength("128.0    ")
    R.text((int(x) - 2, 32, 430, 56), (x, 34), [("key", 17, 400, WHITE, None)], "la")
    tw, gap, right = 66, 5, 792
    xf = right - 5 * tw - 4 * gap
    for i, k in enumerate(("browse", "tag list", "info", "menu", "perform")):
        R.control(k, (xf + i * (tw + gap), 2, xf + i * (tw + gap) + tw, 58))
    R.control("usb", (0, 0, 60, 60))
    # waveform (the engine draws it; the phase rows above stay as drawn)
    R.clear((0, 120, 799, 294), BG)
    R.clear((700, 292, 799, 312), BG)                # ZOOM / GRID: no such thing on the 700
    R.clear((2, 2, 12, 13), BG)                      # corner player tag: the mockup's "2"
    R.clear((98, 79, 133, 93), BG)                   # the cue countdown (orange row)
    R.text((98, 79, 133, 93), (100, 86), [("cuebars", 12, 400, ORANGE, None)], "lm")
    # the orange (this deck) phase row: a live ruler instead of the still one
    R.clear((168, 76, 631, 90), BG)
    R.clear((168, 100, 631, 115), BG)                # the other-deck row: no link data -> a plain line
    d.line((168, 107, 630, 107), fill=V.LOW, width=2)
    d.line((218, 76, 218, 118), fill=WHITE, width=2)
    R.rec.append({"kind": "ruler", "box": (168, 76, 631, 89), "line": 86, "play": 218, "step": 48,
                  "down": False, "c": ORANGE, "tick": DIM, "bar": RED})
    d.line((218, 135, 218, 285), fill=WHITE, width=2)
    d.polygon([(213, 292), (223, 292), (218, 285)], fill=ORANGE)
    wc = {"bg": BG, "low": V.LOW, "mid": V.MID, "high": V.HIGH, "dim": DIM,
          "text": RED, "accent": BG}
    # same maths as view_mockup.draw: centre y 205, half 50, 1.5 entries/px
    R.rec.append({"kind": "waveform", "box": (0, 142, 800, 268), "playhead": 218 / 800,
                  "zoom": 2, "style": "bands", "played": 0.5, "c": wc, "ppx": 1.5,
                  "size": 50 / 59, "exact": True, "pcols": list(V.PAST)})
    # the 700-only buttons: a menu icon in the top bar drops down a row of
    # tabs over the phase rows (the mockup itself is left as it is)
    for k in range(3):
        d.line((406, 22 + k * 7, 428, 22 + k * 7), fill=WHITE, width=2)

    row = ("vinyl brake", "slip", "sync", "memory", "call <", "call >", "rekordbox", "link")
    items, panel = _menu_list(398, 60, 210, 32, row)
    R.menu((398, 4, 438, 56), panel, items, (28, 30, 34), _menu_row)
    # info row
    # player / track numbers as text (the stock pictures came out squashed)
    R.clear((12, 323, 67, 380), BG)
    R.stock("player", (12, 331, 67, 373))           # 72x55 -> 55x42
    R.clear((90, 323, 156, 382), BG)
    R.stock("track", (94, 328, 152, 378))           # 72x62 -> 58x50
    R.clear((268, 336, 444, 384), BG)
    R.text((268, 336, 444, 384), (273, 377), [("time", 46, 300, WHITE, RED),
                                              ("ms3", 24, 300, WHITE, RED)], "ls")
    R.control("time", (268, 322, 414, 384))
    R.clear((591, 326, 639, 341), WHITE)
    R.text((591, 326, 639, 341), (615, 334), [("range", 11, 500, BG, None)], "mm")
    R.control("range", (590, 325, 640, 342))
    R.clear((500, 344, 631, 384), BG)
    R.text((500, 344, 631, 384), (630, 377), [("tempo", 32, 300, WHITE, None)], "rs")
    R.clear((672, 340, 790, 381), BG)
    R.text((672, 340, 790, 381), (764, 377), [("bpm", 40, 300, ORANGE, None),
                                              ("bpm2", 22, 300, ORANGE, None)], "ps")

    def master(dd, r, lit):
        dd.rectangle(r, fill=ORANGE if lit else BG, outline=ORANGE)
        V.text(dd, ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2 + 1), "MASTER", V.font(8, True),
               fill=BG if lit else ORANGE, anchor="mm")
    R.clear((745, 324, 792, 339), BG)
    R.button("master", (747, 326, 790, 337), master)
    # bottom row

    def quant(dd, r, lit):
        col = RED if lit else EDGE
        dd.rectangle(r, fill=BG, outline=col)
        V.text(dd, ((r[0] + r[2]) / 2, r[1] + 4), "QUANTIZE", V.font(7, True),
               fill=RED if lit else DIM, anchor="ma")
        V.text(dd, ((r[0] + r[2]) / 2, r[1] + 22), "1/2", V.font(15),
               fill=RED if lit else DIM, anchor="mm")
    R.clear((12, 388, 67, 421), BG)
    R.button("quantize", (12, 388, 67, 421), quant)
    R.clear((70, 386, 711, 472), BG)
    # same maths as view_mockup.draw: x 80..700, bottom y 444, height 40
    oc = {"bg": BG, "panel": BG, "low": V.LOW, "mid": V.MID, "high": V.HIGH, "dim": DIM, "head": WHITE}
    lighter = [tuple(min(255, int(q * 0.6 + 90)) for q in col) for col in V.NOW]
    R.rec.append({"kind": "overview", "box": (80, 400, 700, 450), "tile": False, "c": oc,
                  "style": 1 | 2, "pcols": lighter})
    R.control("needle", (80, 400, 700, 450))
    R.clear((733, 394, 789, 410), BG)
    R.text((733, 394, 789, 410), (761, 402), [("mt", 11, 500, ORANGE, DIM)], "mm")
    R.clear((712, 428, 794, 472), BG)
    V.text(d, (760, 425), "KEY", V.font(8, True), fill=DIM, anchor="ma")
    R.text((712, 436, 794, 470), (790, 463), [("key", 26, 400, WHITE, None)], "rs")
    return R


# -------------------------------------------------------------- CDJ-1500X --
def build_1500x():
    img = _still("1500x")
    R = _Rec(img)
    d = R.d
    BAR, BG, WHITE, DIM = (22, 23, 26), V.BG, V.WHITE, V.DIM
    ORANGE, RED, GREY, EDGE, BLUE = V.ORANGE, V.RED, V.GREYBTN, V.EDGE, V.X15_BLUE
    R.clear((104, 2, 380, 48), BAR)
    V.sym(d, (106, 7), "♪", 18)
    R.text((120, 3, 380, 29), (122, 5), [("title", 19, 400, WHITE, None)], "la")
    R.text((113, 30, 162, 47), (115, 31), [("len", 13, 400, WHITE, None)], "la")
    V.text(d, (165, 31), "|", V.tfont(13), fill=DIM)
    R.text((174, 30, 214, 47), (176, 31), [("bpm", 13, 400, WHITE, None),
                                           ("bpm2", 13, 400, WHITE, None)], "la")
    V.text(d, (216, 31), "|", V.tfont(13), fill=DIM)
    R.text((225, 30, 300, 47), (227, 31), [("key", 13, 400, WHITE, None)], "la")
    tw, gap, right = 60, 4, 700
    xf = right - 5 * tw - 4 * gap
    for i, k in enumerate(("browse", "tag list", "info", "menu", "perform")):
        R.control(k, (xf + i * (tw + gap), 6, xf + i * (tw + gap) + tw, 44))
    R.control("usb", (0, 0, 53, 50))
    R.clear((704, 6, 768, 44), BAR)          # clock digits -> the live clock (Mac time at install)
    R.text((704, 14, 766, 40), (764, 32), [("clock", 16, 400, WHITE, None)], "rs")
    R.clear((104, 80, 145, 98), BG)          # the cue countdown (blue row)
    R.text((104, 80, 145, 98), (106, 89), [("cuebars", 16, 400, (80, 160, 240), None)], "lm")

    row = ("vinyl brake", "memory", "call <", "call >", "rekordbox", "link")
    items, panel = _menu_list(586, 50, 210, 34, row)
    R.menu((766, 6, 798, 44), panel, items, (28, 30, 34), _menu_row)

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
    R.clear((0, 0, 13, 13), (18, 50, 110))   # corner player tag: USB blue (the mockup's "2" is not this deck)
    # live beat ruler on the blue (own deck) row, ticks scroll past the playhead
    R.rec.append({"kind": "ruler", "box": (180, 83, 790, 100), "line": 89, "play": 400, "step": 48,
                  "down": True, "c": (80, 160, 240), "tick": (150, 150, 155), "bar": RED})
    d.line((400, 112, 400, 306), fill=WHITE, width=2)
    d.polygon([(396, 310), (404, 310), (400, 303)], fill=ORANGE)
    wc = {"bg": BG, "low": V.LOW, "mid": V.MID, "high": V.HIGH, "dim": (120, 120, 124),
          "text": RED, "accent": BG}
    # same maths as view_mockup.wave_strip: centre y 212, half 48, 1.2 entries/px
    R.rec.append({"kind": "waveform", "box": (0, 120, 800, 306), "playhead": 0.5,
                  "zoom": 2, "style": "stack", "played": 1.0, "c": wc, "ppx": 1.2,
                  "size": 48 / 89, "exact": True})
    # info row
    # player / track number: the deck's own pictures, at their own shape
    # (where the deck keeps these two numbers is not found yet)
    # (GATE CUE / SMART CUE / AUTO CUE are CDJ things the 700 can't do)
    R.clear((0, 345, 244, 399), BG)
    R.stock("player", (2, 345, 74, 400))            # 72x55, its own size: readable
    R.stock("track", (84, 340, 156, 402))           # 72x62
    R.clear((246, 360, 410, 399), BG)
    R.text((246, 360, 410, 399), (248, 396), [("time", 42, 300, WHITE, RED),
                                              ("ms3", 20, 300, WHITE, RED)], "ls")
    R.control("time", (246, 348, 362, 398))
    R.clear((416, 364, 486, 392), BG)
    V.text(d, (483, 389), "%", V.font(9), anchor="ls")
    R.text((416, 364, 482, 392), (482, 389), [("tempo", 20, 300, WHITE, None)], "rs")
    R.clear((495, 360, 541, 384), BG)
    R.text((495, 360, 541, 384), (518, 372), [("range", 13, 500, WHITE, None)], "mm")
    R.control("range", (493, 358, 543, 386))
    R.clear((547, 357, 599, 387), BG)
    V.rbox(d, (548, 358, 598, 386), outline=(230, 90, 50), rad=4)
    R.text((549, 359, 597, 385), (573, 372), [("mt", 12, 500, (240, 120, 60), DIM)], "mm")
    R.clear((614, 362, 681, 392), BG)
    R.text((614, 362, 681, 392), (664, 386), [("bpm", 30, 300, WHITE, None),
                                              ("bpm2", 16, 300, WHITE, None)], "ps")
    R.button("sync", (684, 354, 734, 381), gbtn("SYNC", font=V.font(10, True)))
    R.button("master", (740, 354, 792, 381), gbtn("MASTER", font=V.font(10, True)))
    R.clear((686, 383, 740, 393), BG)          # INST.D. (a 3000/1500X thing the 700 can't do)
    # bottom row

    def q(dd, r, lit):
        V.rbox(dd, r, outline=ORANGE if lit else EDGE, fill=BG, rad=3)
        V.text(dd, ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2), "Q  1/2", V.font(10, True),
               fill=ORANGE if lit else DIM, anchor="mm")
    R.clear((2, 400, 55, 421), BG)
    R.button("quantize", (3, 402, 53, 420), q)
    R.clear((0, 422, 70, 479), BG)              # BEAT LOOP 16 (a still picture) + the old SLIP spot
    R.button("slip", (3, 428, 53, 448), gbtn("SLIP", font=V.font(9, True)))
    R.clear((74, 402, 796, 478), BG)
    # same maths as view_mockup.draw_1500x: x 78..790, bottom y 451, height 24
    oc = {"bg": BG, "panel": BG, "low": V.LOW, "mid": V.MID, "high": V.HIGH, "dim": DIM, "head": WHITE}
    R.rec.append({"kind": "overview", "box": (78, 423, 790, 457), "tile": False, "c": oc,
                  "style": 1 | 4, "pcols": list(V.NOW)})
    R.control("needle", (78, 410, 790, 470))
    return R


def compile_view(view):
    R = build_3000() if view == "3000" else build_1500x()
    missing = [k for k in list(S.CONTROLS) + list(S.INDICATORS) if k not in R.have]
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
