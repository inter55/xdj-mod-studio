#!/usr/bin/env python3
"""view_mockup_screens.py -- our mod screens (TRACK FILTER, TOUCH FX) drawn in
the CDJ-3000 and CDJ-1500X view styles at the XDJ-700's 800x480. Mac-only
mock-ups (see docs/THEME_MODES.md); every pixel is drawn here.

  .venv/bin/python tools/view_mockup_screens.py [--theme NAME]
  -> screenshots/view_mockup/{3000,1500x}_{trackfilter_bpmkey,
     trackfilter_mytag,touchfx}_<theme>.png

Track filter layout: 3000 manual p39 (both pages), measured at 800x480.
The 1500X manual has no picture of its filter screen, so the 1500X version
is the same content in the 1500X's own buttons (rounded grey, blue = on).
Touch FX has no Pioneer equivalent: our XY pad + effects in each deck's
pad/button style, over the waveform area of that view's playback screen.
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import view_mockup as V          # noqa: E402

W, H = V.W, V.H
font, tfont, text = V.font, V.tfont, V.text
WHITE, DIM, BG, ORANGE, RED = V.WHITE, V.DIM, V.BG, V.ORANGE, V.RED
SEL = (30, 110, 235)                       # selected blue (both decks)
PANEL3 = (40, 42, 46)                      # 3000 filter panel
CELL3 = (26, 27, 30)                       # 3000 key / tag cell
GREY15 = (58, 60, 64)                      # 1500X button
DOTS = [(150, 60, 160), (220, 40, 40), (226, 120, 40), (226, 200, 40),
        (60, 180, 70), (40, 170, 210), (30, 80, 220), (110, 60, 200)]
KEYS_MAJ = ["B", "F#", "Db", "Ab", "Eb", "Bb", "F", "C", "G", "D", "A", "E"]
KEYS_MIN = ["Abm", "Ebm", "Bbm", "Fm", "Cm", "Gm", "Dm", "Am", "Em", "Bm",
            "F#m", "Dbm"]
TAGS = [("Genre", True, ["Acid House", "Deep House", "Techno", "Nu Disco",
                         "Electro House", "Bass Music"], {1, 3}),
        ("Components", True, ["Synth", "Vocal", "Beat", "Sub Bass",
                              "Percussion", "Piano"], {1, 4}),
        ("Situation", False, ["Main Floor", "Second Floor", "Lounge",
                              "Mid Night", "Morning", "Build up"], set()),
        ("Untitled Column", False, ["My Comment"], set())]
FX = ["FILTER", "CRUSH", "GATE", "ECHO", "PITCH", "FLANGER", "ROLL", "REVERB"]
FX_LIVE = {"FILTER", "CRUSH", "GATE", "PITCH", "ROLL"}


def sym(d, xy, ch, size, fill=WHITE, anchor="la"):
    """symbols MTT Roma lacks (the less-or-equal sign, arrows): Arial Unicode"""
    from PIL import ImageFont
    d.text(xy, ch, font=ImageFont.truetype(
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf", size),
        fill=fill, anchor=anchor)


def rbox(d, r, fill=None, outline=None, w=1, rad=4):
    d.rounded_rectangle(r, radius=rad, fill=fill, outline=outline, width=w)


def check(d, x, y, on, sz=16, col=SEL):
    if on:
        d.rectangle((x, y, x + sz, y + sz), fill=col)
        d.line((x + 3, y + sz // 2, x + sz // 2 - 1, y + sz - 4, x + sz - 3, y + 3),
               fill=WHITE, width=2)
    else:
        d.rectangle((x, y, x + sz, y + sz), outline=(170, 172, 178), width=1)


def track_data():
    w7, w6, beats, cues, path = V.load(V.DEF_DIR)
    for k, col in enumerate((2, 0, 1)):
        V.NORM[k] = max(float(np.percentile(w7[:, col], 99)), 1.0)
        V.NORM6[k] = max(float(np.percentile(w6[:, col], 97)), 1.0)
    base = os.path.splitext(os.path.basename(path))[0]
    title = base.partition(" - ")[2].replace("(Avi", "(Avicii Edit)")
    bpm = beats[0][1] / 100.0
    return w7, w6, beats, cues, title, bpm


def mini_overview(d, w6, x0, x1, base, oh, pos, length, cues=None):
    n6 = len(w6)
    lo6, mi6, hi6 = w6[:, 2], w6[:, 0] * 0.35, w6[:, 1] * 0.2
    nt = max(float(np.percentile(lo6 + mi6 + hi6, 98)), 1.0)
    for x in range(x0, x1):
        i = min(int((x - x0) / (x1 - x0) * n6), n6 - 1)
        y = base
        for v, c in zip((lo6[i], mi6[i], hi6[i]), V.NOW):
            y2 = max(base - oh, y - v / nt * oh)
            if y - y2 >= 0.5:
                d.line((x, round(y2), x, round(y)), fill=c)
            y = y2
    px = x0 + pos / length * (x1 - x0)
    d.line((px, base - oh - 2, px, base + 1), fill=WHITE, width=2)
    for num, ms in sorted((cues or {}).items()):
        x = x0 + ms / 1000.0 / length * (x1 - x0)
        d.rectangle((x - 4, base - oh - 10, x + 4, base - oh - 2),
                    fill=V.CUECOL[(num - 1) % 8])


# ---- compact playback strips (bottom of browse-type screens) -----------------
def strip_3000(d, w6, cues, pos, length, bpm, key, y0=420):
    d.rectangle((0, y0, W, H), fill=BG)
    d.line((0, y0, W, y0), fill=(50, 52, 56))
    V.box(d, (8, y0 + 8, 50, y0 + 52), outline=WHITE)
    text(d, (29, y0 + 12), "PLAYER", font(7, True), fill=DIM, anchor="ma")
    text(d, (29, y0 + 36), "2", font(20, light=True), anchor="mm")
    rem = max(length - pos, 0)
    text(d, (62, y0 + 10), "REMAIN", font(7, True), fill=DIM)
    text(d, (60, y0 + 50), f"{int(rem // 60):02d}:{int(rem % 60):02d}",
         font(32, light=True), anchor="ls")
    mini_overview(d, w6, 165, 560, y0 + 46, 26, pos, length, cues)
    V.box(d, (572, y0 + 8, 604, y0 + 24), outline=ORANGE)
    text(d, (588, y0 + 16), "MT", font(9, True), fill=ORANGE, anchor="mm")
    text(d, (588, y0 + 42), key, font(14), anchor="mm")
    d.rectangle((622, y0 + 8, 660, y0 + 24), fill=(220, 70, 40))
    text(d, (641, y0 + 16), "±10", font(9, True), anchor="mm")
    text(d, (668, y0 + 50), "+0.00", font(18, light=True), anchor="rs")
    V.box(d, (700, y0 + 6, 794, y0 + 54), outline=ORANGE)
    text(d, (705, y0 + 9), "BPM", font(7, True), fill=ORANGE)
    bs = f"{bpm:.1f}"
    text(d, (774, y0 + 50), bs[:-2], font(28, light=True), fill=ORANGE, anchor="rs")
    text(d, (775, y0 + 50), bs[-2:], font(15, light=True), fill=ORANGE, anchor="ls")


def strip_1500x(d, w6, cues, pos, length, bpm, key, y0=430):
    d.rectangle((0, y0, W, H), fill=(14, 15, 17))
    rbox(d, (5, y0 + 5, 46, y0 + 46), outline=V.EDGE, rad=3)
    text(d, (25, y0 + 9), "PLAYER", font(7, True), fill=DIM, anchor="ma")
    text(d, (25, y0 + 32), "2", font(18), anchor="mm")
    rem = max(length - pos, 0)
    text(d, (56, y0 + 7), "REMAIN", font(7, True), fill=DIM)
    text(d, (54, y0 + 46), f"{int(rem // 60):02d}:{int(rem % 60):02d}",
         font(30, light=True), anchor="ls")
    text(d, (146, y0 + 26), "Q", font(10, True), fill=ORANGE, anchor="mm")
    mini_overview(d, w6, 160, 560, y0 + 42, 22, pos, length, cues)   # no VINYL labels (unreadable)
    rbox(d, (574, y0 + 6, 612, y0 + 22), outline=WHITE, rad=3)
    text(d, (593, y0 + 14), "±10", font(9, True), anchor="mm")
    text(d, (626, y0 + 14), "MT", font(9, True), fill=(230, 90, 50), anchor="mm")
    text(d, (640, y0 + 44), "+0.00%", font(13), anchor="rs")
    rbox(d, (650, y0 + 5, 796, y0 + 46), outline=V.EDGE, rad=3)
    text(d, (657, y0 + 9), "BPM", font(7, True), fill=DIM)
    text(d, (790, y0 + 26), key, font(11), fill=DIM, anchor="rm")
    bs = f"{bpm:.1f}"
    text(d, (735, y0 + 43), bs[:-2], font(26, light=True), anchor="rs")
    text(d, (736, y0 + 43), bs[-2:], font(14, light=True), anchor="ls")


# ---- TRACK FILTER ---------------------------------------------------------------
def related(key):
    """Camelot neighbours of a minor key name: same, +-1 minor, relative major"""
    i = KEYS_MIN.index(key)
    return {("m", i), ("m", (i - 1) % 12), ("m", (i + 1) % 12), ("M", i)}


def filter_bpmkey_body(d, x0, y0, x1, style, bpm, rng, key):
    """the BPM / KEY / RATING / COLOR panel; style '3000' or '1500x'"""
    btn = (lambda r, lab, on=False, f=font(14):
           (rbox(d, r, fill=SEL if on else (GREY15 if style == "1500x" else CELL3),
                 outline=(80, 82, 88) if style == "3000" and not on else None,
                 rad=4 if style == "1500x" else 1),
            text(d, ((r[0] + r[2]) // 2, (r[1] + r[3]) // 2), lab, f, anchor="mm")))
    lo, hi = bpm * (1 - rng / 100.0), bpm * (1 + rng / 100.0)
    # row 1: BPM
    btn((x0 + 8, y0 + 32, x0 + 55, y0 + 72), "RESET", f=font(10, True))
    for k, (lab, dx, dy) in enumerate((("+10", 63, 9), ("+1", 120, 9),
                                       ("-10", 63, 55), ("-1", 120, 55))):
        btn((x0 + dx, y0 + dy, x0 + dx + 50, y0 + dy + 39), lab, f=font(19))
    text(d, (x0 + 210, y0 + 58), f"{bpm:.0f}", font(30, light=True), anchor="ls")
    text(d, (x0 + 262, y0 + 58), "BPM", font(9), anchor="ls")
    sym(d, (x0 + 290, y0 + 58), "≦", 22, anchor="ls")
    text(d, (x0 + 318, y0 + 58), "±", font(22, light=True), anchor="ls")
    text(d, (x0 + 350, y0 + 58), f"{rng:.0f}", font(30, light=True), anchor="ls")
    text(d, (x0 + 372, y0 + 58), "%", font(10), anchor="ls")
    text(d, (x0 + 255, y0 + 80), f"{lo:.1f} - {hi:.1f}  BPM", font(11), fill=DIM,
         anchor="ls")
    sx0, sx1, sy = x0 + 450, x0 + 640, y0 + 50
    d.line((sx0, sy, sx1, sy), fill=(70, 72, 78), width=3)
    kx = sx0 + (sx1 - sx0) * rng / 8.0
    d.line((sx0, sy, kx, sy), fill=SEL, width=3)
    d.ellipse((kx - 11, sy - 11, kx + 11, sy + 11), fill=WHITE)
    d.line((x0, y0 + 98, x1, y0 + 98), fill=(70, 72, 78))
    # rows 2/3: key grid, related keys selected
    rel = related(key)
    cw = (x1 - x0 - 16) / 12.0
    for row, (names, kind) in enumerate(((KEYS_MAJ, "M"), (KEYS_MIN, "m"))):
        for i, n in enumerate(names):
            cx = x0 + 8 + i * cw
            r = (int(cx), y0 + 108 + row * 46, int(cx + cw - 6), y0 + 146 + row * 46)
            on = (kind, i) in rel
            btn(r, n, on=on, f=font(15))
            if on and (kind, i) == ("m", KEYS_MIN.index(key)):
                d.rectangle((r[0] - 1, r[1] - 1, r[2] + 1, r[3] + 1), outline=WHITE)
    d.line((x0, y0 + 202, x1, y0 + 202), fill=(70, 72, 78))
    # row 4: rating
    r = (x0 + 8, y0 + 212, x0 + 340, y0 + 252)
    rbox(d, r, fill=GREY15 if style == "1500x" else CELL3,
         outline=(80, 82, 88) if style == "3000" else None, rad=4 if style == "1500x" else 1)
    for i in range(5):
        cx, cy, rr = x0 + 58 + i * 58, y0 + 232, 13
        pts = []
        for k in range(10):
            a = -np.pi / 2 + k * np.pi / 5
            rad = rr if k % 2 == 0 else rr * 0.45
            pts.append((cx + rad * np.cos(a), cy + rad * np.sin(a)))
        if i < 3:
            d.polygon(pts, fill=WHITE)
        else:
            d.polygon(pts, outline=WHITE)
    d.line((x0, y0 + 262, x1, y0 + 262), fill=(70, 72, 78))
    # row 5: colours
    r = (x0 + 8, y0 + 272, x0 + 470, y0 + 312)
    rbox(d, r, fill=GREY15 if style == "1500x" else CELL3,
         outline=(80, 82, 88) if style == "3000" else None, rad=4 if style == "1500x" else 1)
    for i, c in enumerate(DOTS):
        cx, cy = x0 + 36 + i * 57, y0 + 292
        if i in (1, 5):
            d.ellipse((cx - 13, cy - 13, cx + 13, cy + 13), fill=c)
        else:
            d.ellipse((cx - 13, cy - 13, cx + 13, cy + 13), outline=c, width=3)


def filter_mytag_body(d, x0, y0, x1, style):
    cw = (x1 - x0) / 4.0
    for k, (name, on, items, sel) in enumerate(TAGS):
        cx = x0 + k * cw
        check(d, int(cx + 8), y0 + 8, on)
        text(d, (cx + 32, y0 + 16), name, font(15, True), anchor="lm")
        text(d, (cx + 50, y0 + 50), "AND", font(15), fill=SEL if on else (70, 90, 130),
             anchor="mm")
        text(d, (cx + 120, y0 + 50), "OR", font(15), fill=(120, 122, 128), anchor="mm")
        rbox(d, (int(cx + 4), y0 + 66, int(cx + cw - 6), y0 + 312),
             fill=(30, 31, 34) if style == "3000" else (24, 25, 28), rad=1 if style == "3000" else 4)
        for i, it in enumerate(items):
            r = (int(cx + 10), y0 + 72 + i * 39, int(cx + cw - 12), y0 + 106 + i * 39)
            s_ = i in sel
            rbox(d, r, fill=SEL if s_ else ((40, 42, 46) if style == "3000" else GREY15),
                 rad=1 if style == "3000" else 4)
            text(d, (r[0] + 8, (r[1] + r[3]) // 2), it, font(17), anchor="lm")
    d.rectangle((x0, y0 - 1, x1, y0 + 30), outline=None)


def trackfilter(view, page, data):
    w7, w6, beats, cues, title, bpm = data
    length = len(w7) / 150.0
    pos = 95.0
    key = "Am"
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    if view == "3000":
        # top bar
        d.rectangle((0, 0, W, 62), fill=(22, 23, 26))
        d.rectangle((0, 0, 58, 62), fill=(20, 60, 140))
        d.rectangle((0, 0, 11, 12), fill=BG)
        text(d, (5, 6), "2", font(9, True), anchor="mm")
        d.rectangle((24, 12, 34, 28), outline=WHITE)
        text(d, (29, 46), "USB", font(11, True), anchor="mm")
        text(d, (137, 33), "TRACK FILTER", font(20), anchor="lm")
        d.rectangle((566, 14, 632, 52), fill=(44, 46, 50))
        text(d, (599, 33), "- RESET", font(12), anchor="mm")
        seg = (("BPM/KEY", page == "bpmkey"), ("MY TAG", page == "mytag"))
        for i, (lab, on) in enumerate(seg):
            x = 648 + i * 74
            d.rectangle((x, 10, x + 72, 56), fill=(110, 112, 118) if on else (50, 52, 56))
            text(d, (x + 36, 33), lab, font(12), anchor="mm")
        d.rectangle((646, 8, 796, 58), outline=(90, 92, 98))
        if page == "bpmkey":
            # left column
            d.rectangle((0, 70, 100, 416), fill=(18, 19, 21))
            for lab, y, on in (("BPM", 118, True), ("KEY", 226, True),
                               ("RATING", 306, False), ("COLOR", 366, False)):
                check(d, 12, y - 8, on)
                text(d, (36, y), lab, font(12), anchor="lm")
            d.rectangle((12, 150, 94, 192), fill=(44, 46, 50), outline=(90, 92, 98))
            text(d, (53, 164), "MASTER", font(11), anchor="mm")
            text(d, (53, 178), "PLAYER", font(11), anchor="mm")
            d.rectangle((108, 70, 796, 416), fill=PANEL3)
            filter_bpmkey_body(d, 108, 76, 796, "3000", bpm, 6, key)
        else:
            d.rectangle((0, 70, W, 416), fill=PANEL3)
            filter_mytag_body(d, 4, 76, 796, "3000")
        strip_3000(d, w6, cues, pos, length, bpm, key)
    else:
        # 1500X: status bar with the 700 tabs, then a title row like its browse
        d.rectangle((0, 0, W, 50), fill=(22, 23, 26))
        d.rectangle((0, 0, 53, 50), fill=(18, 50, 110))
        d.rectangle((0, 0, 11, 11), fill=BG)
        text(d, (5, 5), "2", font(9, True), anchor="mm")
        d.rectangle((21, 12, 31, 28), outline=WHITE)
        text(d, (26, 39), "USB", font(10), anchor="mm")
        tabs = ("BROWSE", "TAG\nLIST", "INFO", "MENU", "PERFORM")
        for i, lab in enumerate(tabs):
            x = 64 + i * 64
            rbox(d, (x, 6, x + 60, 44), fill=SEL if lab == "BROWSE" else GREY15, rad=4)
            V.lines(d, (x + 30, 25), lab, font(10, True))
        V.clock(d)
        for k in range(3):
            d.line((774, 17 + k * 7, 792, 17 + k * 7), fill=WHITE, width=2)
        rbox(d, (5, 56, 53, 92), fill=GREY15, rad=14)
        d.arc((22, 62, 38, 76), 270, 90, fill=WHITE, width=2)
        d.line((22, 76, 30, 76), fill=WHITE, width=2)
        d.line((22, 62, 30, 62), fill=WHITE, width=2)
        d.polygon([(19, 62), (24, 58), (24, 66)], fill=WHITE)
        text(d, (29, 85), "BACK", font(8, True), anchor="mm")
        text(d, (64, 64), "TRACK FILTER", tfont(20), anchor="lm")
        text(d, (64, 84), "USB", font(10), fill=DIM, anchor="lm")
        rbox(d, (560, 58, 628, 92), fill=GREY15, rad=4)
        text(d, (594, 75), "RESET", font(11, True), anchor="mm")
        for i, (lab, on) in enumerate((("BPM / KEY", page == "bpmkey"),
                                       ("MY TAG", page == "mytag"))):
            x = 636 + i * 80
            rbox(d, (x, 58, x + 76, 92), fill=SEL if on else GREY15, rad=4)
            text(d, (x + 38, 75), lab, font(11, True), anchor="mm")
        if page == "bpmkey":
            for lab, y, on in (("BPM", 136, True), ("KEY", 240, True),
                               ("RATING", 320, False), ("COLOR", 380, False)):
                check(d, 10, y - 8, on)
                text(d, (34, y), lab, font(12, True), anchor="lm")
            rbox(d, (8, 160, 96, 198), fill=GREY15, rad=4)
            text(d, (52, 172), "MASTER", font(10, True), anchor="mm")
            text(d, (52, 186), "PLAYER", font(10, True), anchor="mm")
            rbox(d, (104, 100, 796, 424), fill=(30, 31, 34), rad=6)
            filter_bpmkey_body(d, 104, 104, 796, "1500x", bpm, 6, key)
        else:
            rbox(d, (4, 100, 796, 424), fill=(30, 31, 34), rad=6)
            filter_mytag_body(d, 4, 104, 796, "1500x")
        strip_1500x(d, w6, cues, pos, length, bpm, key)
    return img


# ---- TOUCH FX -------------------------------------------------------------------
def touchfx(view, data):
    w7, w6, beats, cues, title, bpm = data
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    V.FONTSET[0] = view
    if view == "3000":
        lo = np.convolve(w7[:, 2], np.ones(1200) / 1200, "valid")
        pos = float(np.argmax(lo)) / 150.0 + 1.0
        V.draw(d, img, w7, w6, beats, cues, title, "", pos, bpm, "Am")
        y0, y1 = 64, 318
        d.rectangle((0, y0, W, y1), fill=BG)
        cell, edge, rad = (34, 35, 38), (78, 80, 86), 1
    else:
        V.draw_1500x(d, img, w7, w6, beats, cues, title, "", 133.3, bpm, "Am",
                     ph=V.phrases(V.DEF_DIR), other=None)
        y0, y1 = 56, 340
        d.rectangle((60, y0, W, y1), fill=BG)
        d.rectangle((0, 102, 60, y1), fill=BG)
        cell, edge, rad = GREY15, None, 5
    # mode tabs (PERFORM sub-screens), segmented like each deck's own tabs
    modes = ("HOT CUE", "BEAT JUMP", "KEY SHIFT", "STEMS", "TOUCH FX")
    tx0 = 70 if view == "3000" else 66
    for i, m in enumerate(modes):
        x = tx0 + i * 98
        on = m == "TOUCH FX"
        if view == "3000":
            d.rectangle((x, y0 + 4, x + 94, y0 + 28),
                        fill=(110, 112, 118) if on else (44, 46, 50))
        else:
            rbox(d, (x, y0 + 4, x + 94, y0 + 30), fill=SEL if on else GREY15, rad=4)
        text(d, (x + 47, y0 + 17), m, font(11, True), anchor="mm")
    # DEPTH fader (left)
    top = y0 + 40 if view == "3000" else 112      # 1500X: under its BACK button
    fy0, fy1 = top + 12, y1 - 14
    text(d, (30, top), "DEPTH", font(9, True), fill=DIM, anchor="mm")
    if view == "3000":
        d.rectangle((14, fy0, 46, fy1), fill=cell, outline=edge)
    else:
        rbox(d, (14, fy0, 46, fy1), fill=cell, rad=5)
    fill_y = fy1 - (fy1 - fy0) * 0.78
    d.rectangle((18, fill_y, 42, fy1 - 4), fill=ORANGE)
    text(d, (30, fy1 + 2), "78%", font(8), fill=DIM, anchor="ma")
    # XY pad
    px0, py0, px1, py1 = 62, y0 + 40, 560, y1 - 6
    if view == "3000":
        d.rectangle((px0, py0, px1, py1), fill=(16, 17, 19), outline=edge)
    else:
        rbox(d, (px0, py0, px1, py1), fill=(18, 19, 22), outline=(60, 62, 68), rad=8)
    for k in range(1, 4):
        gx = px0 + (px1 - px0) * k / 4
        d.line((gx, py0 + 2, gx, py1 - 2), fill=(36, 38, 42))
        gy = py0 + (py1 - py0) * k / 4
        d.line((px0 + 2, gy, px1 - 2, gy), fill=(36, 38, 42))
    text(d, (px0 + 8, py0 + 6), "FILTER", font(13, True))
    sym(d, (px1 - 8, py0 + 4), "↑", 11, fill=DIM, anchor="ra")
    text(d, (px1 - 20, py0 + 6), "RESONANCE", font(9, True), fill=DIM, anchor="ra")
    text(d, (px0 + 8, py1 - 6), "CUTOFF", font(9, True), fill=DIM, anchor="ls")
    sym(d, (px0 + 52, py1 - 5), "→", 11, fill=DIM, anchor="ls")
    fx, fy = px0 + (px1 - px0) * 0.62, py0 + (py1 - py0) * 0.38
    acc = ORANGE if view == "3000" else SEL
    d.line((fx, py0 + 2, fx, py1 - 2), fill=acc, width=1)
    d.line((px0 + 2, fy, px1 - 2, fy), fill=acc, width=1)
    d.ellipse((fx - 9, fy - 9, fx + 9, fy + 9), outline=WHITE, width=2)
    d.ellipse((fx - 3, fy - 3, fx + 3, fy + 3), fill=WHITE)
    # effects 2x4 + FX ON / HOLD (right)
    bx0, bw, bh, gap = 572, 108, 32, 6
    for i, name in enumerate(FX):
        x = bx0 + (i % 2) * (bw + gap)
        y = y0 + 40 + (i // 2) * (bh + gap)
        live = name in FX_LIVE
        on = name == "FILTER"
        if view == "3000":
            d.rectangle((x, y, x + bw, y + bh),
                        fill=ORANGE if on else cell, outline=edge)
        else:
            rbox(d, (x, y, x + bw, y + bh), fill=SEL if on else cell, rad=5)
        text(d, (x + bw // 2, y + bh // 2), name, font(12, True),
             fill=WHITE if live else (110, 112, 118), anchor="mm")
    yb = y0 + 40 + 4 * (bh + gap) + 4
    for i, (lab, on) in enumerate((("FX ON", True), ("HOLD", False))):
        x = bx0 + i * (bw + gap)
        r = (x, yb, x + bw, y1 - 6)
        if view == "3000":
            d.rectangle(r, fill=(150, 30, 25) if on else cell,
                        outline=(240, 80, 60) if on else edge)
        else:
            rbox(d, r, fill=(140, 45, 25) if on else cell,
                 outline=(230, 90, 50) if on else None, rad=5)
        text(d, (x + bw // 2, (r[1] + r[3]) // 2), lab, font(14, True), anchor="mm")
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--theme", default="stock")
    a = ap.parse_args()
    data = track_data()
    out = os.environ.get("XDJ_MOCK_OUT") or os.path.join(os.path.dirname(HERE), "screenshots/view_mockup"); os.makedirs(out, exist_ok=True)
    os.makedirs(out, exist_ok=True)
    for view in ("3000", "1500x"):
        V.FONTSET[0] = view
        shots = {"trackfilter_bpmkey": trackfilter(view, "bpmkey", data),
                 "trackfilter_mytag": trackfilter(view, "mytag", data),
                 "touchfx": touchfx(view, data)}
        for name, im in shots.items():
            p = os.path.join(out, f"{view}_{name}_{a.theme}.png")
            V.theme(im, a.theme).save(p)
            print(p)


if __name__ == "__main__":
    main()


# ---- PERFORM pad panels (pads under a shorter waveform) ---------------------
MODES = ("HOT CUE", "BEAT JUMP", "KEY SHIFT", "STEMS", "TOUCH FX")


def pad(d, view, r, label, on=False, dim=False, notch=None, colour=None,
        sel=False, muted=False):
    """one performance pad in that deck's style"""
    x0, y0, x1, y1 = r
    if view == "3000":
        d.rectangle(r, fill=(52, 54, 58) if not on else (226, 110, 40),
                    outline=(120, 122, 128))
        for yy in range(y0 + 2, y1 - 1, 3):             # pad texture
            d.line((x0 + 2, yy, x1 - 2, yy), fill=(46, 48, 52) if not on else (214, 100, 34))
    else:
        rbox(d, r, fill=SEL if on else (44, 46, 50),
             outline=(150, 152, 158) if not on else None, rad=6)
    if colour:
        d.rectangle((x0 + 4, y0 + 4, x1 - 4, y0 + 8), fill=colour)
    if muted:
        for k in range(x0 - (y1 - y0), x1, 8):
            d.line((max(k, x0 + 1), y0 + 1 + max(0, x0 - k), min(k + (y1 - y0), x1 - 1),
                    y1 - 1 - max(0, k + (y1 - y0) - x1)), fill=(80, 40, 40))
        rbox(d, (x1 - 40, y0 + 6, x1 - 6, y0 + 18), fill=(200, 60, 40), rad=2)
        text(d, (x1 - 23, y0 + 12), "MUTE", font(7, True), anchor="mm")
    if notch:
        nx = (x0 + x1) // 2 if notch == "c" else (x1 - 26 if notch == "r" else x0 + 6)
        d.polygon([(nx, y0), (nx + 20, y0), (nx + 16, y0 + 8), (nx + 4, y0 + 8)],
                  fill=(150, 152, 158) if view == "1500x" else (90, 92, 98))
        if notch in ("l", "r"):          # jump direction: << on the back pad, >> forward
            cx, ay = (x0 + x1) // 2, y1 - 9
            for k in (-6, 2):
                ax = cx + k
                tri = ([(ax + 6, ay - 4), (ax + 6, ay + 4), (ax, ay)] if notch == "r" else
                       [(ax, ay - 4), (ax, ay + 4), (ax + 6, ay)])
                d.polygon(tri, fill=(200, 202, 208))
    text(d, ((x0 + x1) // 2, (y0 + y1) // 2 - (3 if notch in ("l", "r") else -2)), label, font(16, light=False),
         fill=(120, 122, 128) if dim else WHITE, anchor="mm")
    if sel:
        if view == "3000":
            d.rectangle((x0 - 1, y0 - 1, x1 + 1, y1 + 1), outline=ORANGE, width=2)
        else:
            rbox(d, (x0 - 2, y0 - 2, x1 + 2, y1 + 2), outline=SEL, w=2, rad=7)


def mode_tabs(d, view, y, mode, x0=None):
    if x0 is None:                       # centre the row on the screen
        x0 = (W - (len(MODES) * 92 - 4)) // 2
    for i, m in enumerate(MODES):
        x = x0 + i * 92
        on = m == mode
        if view == "3000":
            d.rectangle((x, y, x + 88, y + 16), fill=(110, 112, 118) if on else (40, 42, 46))
        else:
            rbox(d, (x, y, x + 88, y + 17), fill=SEL if on else GREY15, rad=4)
        text(d, (x + 44, y + 9), m, font(9, True), anchor="mm")


def panel_for(view, mode):
    def draw_panel(d, y0, y1):
        d.rectangle((0, y0 - 2, W, y1), fill=BG)
        mode_tabs(d, view, y0, mode)
        py0, py1 = y0 + 24, y1 - 4
        if view == "3000":           # outlined panel like the 3000's BEAT JUMP screen
            d.rectangle((10, py0 - 3, 790, py1 + 3), outline=SEL, width=2)
        x0, x1 = 18, 792              # pads mirror the panel; the last pad ends 782
        if mode == "BEAT JUMP":
            sizes = (4, 8, 16, 32)
            x1 = 782 - 58                 # page switch [1|2] on the right
            gw = (x1 - x0) / 4.0
            for i, n in enumerate(sizes):
                gx = x0 + i * gw
                pad(d, view, (int(gx), py0, int(gx + gw / 2 - 4), py1), str(n), notch="r")
                pad(d, view, (int(gx + gw / 2), py0, int(gx + gw - 10), py1), str(n),
                    notch="l")
            page(d, view, py0, py1, ("1", "2"), 1)
        elif mode == "HOT CUE":
            x1 = 782 - 108                # room for the A-C / D-F / G-H switch
            gw = (x1 - x0) / 3.0
            cues = (("D", (150, 60, 220), "1:15.0"), ("E", (40, 200, 120), "2:04.5"),
                    ("F", None, None))
            for i, (lab, c, t) in enumerate(cues):
                gx = x0 + i * gw
                r = (int(gx), py0, int(gx + gw - 10), py1)
                pad(d, view, r, "", colour=c)
                text(d, (r[0] + 10, (py0 + py1) // 2 + 2), lab, font(20, True),
                     fill=WHITE if c else (120, 122, 128), anchor="lm")
                text(d, (r[2] - 10, (py0 + py1) // 2 + 2), t or "EMPTY", font(11),
                     fill=DIM, anchor="rm")
            page(d, view, py0, py1, ("A-C", "D-F", "G-H"), 1, wide=True)
        elif mode == "KEY SHIFT":
            x1 = 782                      # symmetric about the screen centre (400)
            mid = (x0 + x1) // 2
            cyy = (py0 + py1) // 2
            pad(d, view, (x0 + 40, py0, x0 + 170, py1), "Bbm")
            d.polygon([(x0 + 160, cyy - 7), (x0 + 160, cyy + 7), (x0 + 151, cyy)], fill=WHITE)
            pad(d, view, (x1 - 170, py0, x1 - 40, py1), "Cm")
            d.polygon([(x1 - 160, cyy - 7), (x1 - 160, cyy + 7), (x1 - 151, cyy)], fill=WHITE)
            for k in range(14):
                xx = x0 + 186 + k * 6
                d.line((xx, py0 + 6, xx, py1 - 6), fill=(110, 112, 118))
                xx2 = x1 - 186 - k * 6
                d.line((xx2, py0 + 6, xx2, py1 - 6), fill=(110, 112, 118))
            r = (mid - 52, py0, mid + 52, py1)
            pad(d, view, r, "")
            text(d, (mid - 18, (py0 + py1) // 2 - 4), "Bm", font(18), anchor="mm")
            d.rectangle((mid + 10, py0 + 6, mid + 44, py0 + 26), fill=WHITE)
            text(d, (mid + 27, py0 + 16), "+2", font(12, True), fill=BG, anchor="mm")
            text(d, (mid, py1 - 8), "RESET", font(8, True), fill=DIM, anchor="mm")
        elif mode == "STEMS":
            names = (("VOCALS", (230, 80, 120)), ("DRUMS", (240, 150, 40)),
                     ("BASS", (60, 140, 240)), ("OTHER", (120, 200, 100)))
            gw = (x1 - x0) / 4.0
            for i, (n, c) in enumerate(names):
                gx = x0 + i * gw
                pad(d, view, (int(gx), py0, int(gx + gw - 10), py1), n,
                    colour=None if n == "DRUMS" else c, muted=n == "DRUMS",
                    dim=n == "DRUMS")
    return draw_panel


def page(d, view, py0, py1, labels, on, wide=False):
    """page switch at the right, like the 3000's (1)(2) / 1500X's [1|2]"""
    w = 26 if not wide else 34
    x = 782 - w * len(labels) - 4
    cy = (py0 + py1) // 2
    if view == "3000":
        d.rounded_rectangle((x - 2, cy - 14, 782, cy + 14), radius=14, outline=(150, 152, 158))
    else:
        d.rectangle((x - 2, cy - 14, 782, cy + 14), outline=WHITE)
    for i, lab in enumerate(labels):
        cx = x + w * i + w // 2
        if i == on:
            if view == "3000":
                d.ellipse((cx - 12, cy - 12, cx + 12, cy + 12), fill=WHITE)
            else:
                d.rectangle((cx - w // 2 + 2, cy - 11, cx + w // 2 - 2, cy + 11), fill=(180, 182, 188))
        text(d, (cx, cy), lab, font(10 if wide else 13, True),
             fill=BG if i == on else DIM, anchor="mm")


def perform(view, mode, data):
    w7, w6, beats, cues, title, bpm = data
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    V.FONTSET[0] = view
    if view == "3000":
        lo = np.convolve(w7[:, 2], np.ones(1200) / 1200, "valid")
        pos = float(np.argmax(lo)) / 150.0 + 1.0
        V.draw(d, img, w7, w6, beats, cues, title, "", pos, bpm, "Am",
               panel=panel_for(view, mode))
    else:
        V.draw_1500x(d, img, w7, w6, beats, cues, title, "", 133.3, bpm, "Am",
                     ph=V.phrases(V.DEF_DIR), other=None, panel=panel_for(view, mode))
    return img


def main_perform(theme="stock"):
    data = track_data()
    out = os.environ.get("XDJ_MOCK_OUT") or os.path.join(os.path.dirname(HERE), "screenshots/view_mockup"); os.makedirs(out, exist_ok=True)
    for view in ("3000", "1500x"):
        for mode in ("HOT CUE", "BEAT JUMP", "KEY SHIFT", "STEMS"):
            im = perform(view, mode, data)
            p = os.path.join(out, f"{view}_perform_{mode.replace(' ', '').lower()}_{theme}.png")
            V.theme(im, theme).save(p)
            print(p)


# ---- UTILITY (list) + SHORTCUT (quick settings) -----------------------------
# References: 3000 manual p73 (UTILITY) + p79 (SHORTCUT); 1500X manual p106 +
# p117 and AlphaTheta's SHORTCUT product shot. Our rows sit in their own
# MODS category; MY SETTINGS' rows become SHORTCUT tiles (both decks have
# that screen, the 700 does not).
UT_CATS3 = ("DJ\nSETTING", "DISPLAY\n(LCD)", "DISPLAY\n(INDICATOR)", "PRO DJ\nLINK",
            "SYSTEM", "MODS", "INFO")
UT_ROWS = (("MODS", "ON"), ("VIEW", "3000"), ("THEME", "NEON PURPLE"),
           ("WAVEFORM COLOR", "3-BAND"), ("PHASE METER", "TYPE 1"),
           ("HOT CUE COLORS", "8 COLORS"), ("HOT CUE GATE", "OFF"),
           ("VINYL BRAKE LENGTH", "2X"), ("QUANTIZE BEAT VALUE", "1/2 BEAT"),
           ("TRACK FILTER", ""))
UT_SEL = 1
UT_OPTS = ("CLASSIC", "3000", "1500X", "CUSTOM")


def sentence(s):
    keep = {"3000", "1500X", "1/2", "2X", "8", "3-BAND"}
    out = []
    for i, w in enumerate(s.split(" ")):
        out.append(w if w in keep else (w.capitalize() if i == 0 else w.lower()))
    s = " ".join(out)
    return s.replace("Neon purple", "Neon Purple").replace("Type 1", "Type 1")


def radio(d, x, y, on, col=SEL):
    d.ellipse((x, y, x + 14, y + 14), outline=WHITE, width=1)
    if on:
        d.ellipse((x + 3, y + 3, x + 11, y + 11), fill=col)


def utility(view, data):
    w7, w6, beats, cues, title, bpm = data
    length = len(w7) / 150.0
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    V.FONTSET[0] = view
    if view == "3000":
        d.rectangle((0, 0, W, 52), fill=(22, 23, 26))
        text(d, (18, 27), "UTILITY", font(20), anchor="lm")
        text(d, (788, 27), "Ver.1.15  MOD 1.4", font(12), fill=DIM, anchor="rm")
        top, rh, bot = 60, 34, 414
        d.rectangle((0, top, 58, bot), fill=(18, 19, 21))
        for i, c in enumerate(UT_CATS3):
            y = top + 6 + i * 46
            if c == "MODS":
                d.rectangle((0, y - 4, 58, y + 38), fill=(70, 72, 78))
            ls = c.split("\n")
            for k, ln in enumerate(ls):
                text(d, (29, y + 17 + (k - (len(ls) - 1) / 2) * 11), ln,
                     font(8 if len(ln) > 8 else 9, True), anchor="mm",
                     fill=WHITE if c == "MODS" else DIM)
        d.rectangle((64, top, 538, bot), fill=(24, 25, 28))
        for i, (lab, val) in enumerate(UT_ROWS):
            y = top + i * rh
            if i == UT_SEL:
                d.rectangle((64, y, 538, y + rh - 2), fill=SEL)
            d.line((64, y + rh - 1, 538, y + rh - 1), fill=(48, 50, 54))
            text(d, (72, y + rh // 2), lab, font(15), anchor="lm")
            if val:
                text(d, (528, y + rh // 2), val, font(13),
                     fill=WHITE if i == UT_SEL else DIM, anchor="rm")
            else:
                d.polygon([(518, y + 10), (518, y + 24), (528, y + 17)], fill=WHITE)
        d.rectangle((544, top, 796, bot), fill=(24, 25, 28))
        for i, o in enumerate(UT_OPTS):
            y = top + i * rh
            d.line((544, y + rh - 1, 796, y + rh - 1), fill=(48, 50, 54))
            radio(d, 554, y + 10, o == "3000")
            text(d, (578, y + rh // 2), o, font(15), anchor="lm")
        strip_3000(d, w6, cues, 95.0, length, bpm, "Am")
    else:
        d.rectangle((0, 0, W, 50), fill=(22, 23, 26))
        d.line((14, 15, 30, 31), fill=WHITE, width=2)
        d.line((14, 31, 30, 15), fill=WHITE, width=2)
        text(d, (44, 25), "Utility", font(19), anchor="lm")
        V.clock(d)
        for k in range(3):
            d.line((774, 17 + k * 7, 792, 17 + k * 7), fill=WHITE, width=2)
        top, rh, bot = 56, 36, 424
        d.rectangle((0, top, 50, bot), fill=(18, 19, 21))
        cats = ("DJ", "Disp", "Ind.", "Link", "Sys", "Mods", "Info")
        for i, c in enumerate(cats):
            y = top + 8 + i * 48
            if c == "Mods":
                rbox(d, (3, y - 4, 47, y + 32), fill=(70, 72, 78), rad=4)
            text(d, (25, y + 14), c, font(10, c == "Mods"),
                 fill=WHITE if c == "Mods" else DIM, anchor="mm")
        d.rectangle((56, top, 540, bot), fill=(20, 21, 24))
        for i, (lab, val) in enumerate(UT_ROWS):
            y = top + i * rh
            if i == UT_SEL:
                rbox(d, (58, y + 1, 538, y + rh - 2), fill=SEL, rad=4)
            else:
                d.line((64, y + rh - 1, 532, y + rh - 1), fill=(44, 46, 50))
            text(d, (68, y + rh // 2), sentence(lab), font(15), anchor="lm")
            if val:
                text(d, (528, y + rh // 2), sentence(val), font(13),
                     fill=WHITE if i == UT_SEL else DIM, anchor="rm")
            else:
                d.polygon([(518, y + 11), (518, y + 25), (528, y + 18)], fill=WHITE)
        d.rectangle((546, top, 796, bot), fill=(20, 21, 24))
        for i, o in enumerate(UT_OPTS):
            y = top + i * rh
            d.line((552, y + rh - 1, 790, y + rh - 1), fill=(44, 46, 50))
            radio(d, 556, y + 11, o == "3000")
            text(d, (580, y + rh // 2), sentence(o), font(15), anchor="lm")
        strip_1500x(d, w6, cues, 95.0, length, bpm, "Am")
    return img


def seg(d, view, x, y, labels, on, w=62, h=30, icons=None):
    """segmented buttons; 3000 = square grey cells, 1500X = flat cells in a row"""
    for i, lab in enumerate(labels):
        r = (x + i * w, y, x + (i + 1) * w - 1, y + h)
        sel = i == on
        if view == "3000":
            d.rectangle(r, fill=SEL if sel else (36, 38, 42), outline=(120, 122, 128))
        else:
            d.rectangle(r, fill=SEL if sel else (46, 48, 52))
        ty = y + h // 2 + (6 if icons else 0)
        if icons:
            icons(d, i, (r[0] + 10, y + 5, r[2] - 10, y + 13))
        f = font(9 if icons else (11 if view == "3000" else 12), view == "3000")
        if "\n" in lab:
            l1, l2 = lab.split("\n")
            f2 = font(9, view == "3000")
            text(d, ((r[0] + r[2]) // 2, ty - 6), l1, f2, anchor="mm")
            text(d, ((r[0] + r[2]) // 2, ty + 6), l2, f2, anchor="mm")
        else:
            text(d, ((r[0] + r[2]) // 2, ty), lab, f, anchor="mm")


def wave_icon(d, i, r):
    x0, y0, x1, y1 = r
    if i == 0:
        d.rectangle(r, fill=(40, 110, 230))
    elif i == 1:
        cols = [(230, 50, 50), (240, 160, 40), (230, 230, 60), (60, 200, 80),
                (40, 160, 230), (150, 70, 220)]
        n = len(cols)
        for k, c in enumerate(cols):
            d.rectangle((x0 + (x1 - x0) * k // n, y0, x0 + (x1 - x0) * (k + 1) // n, y1), fill=c)
    else:
        third = (x1 - x0) // 3
        d.rectangle((x0, y0, x0 + third, y1), fill=(230, 225, 210))
        d.rectangle((x0 + third, y0, x0 + 2 * third, y1), fill=(240, 150, 40))
        d.rectangle((x0 + 2 * third, y0, x1, y1), fill=(40, 110, 230))


def shortcut(view, data):
    w7, w6, beats, cues, title, bpm = data
    length = len(w7) / 150.0
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    V.FONTSET[0] = view
    up = (lambda s: s.upper()) if view == "3000" else (lambda s: s)
    cap = lambda xy, s: text(d, xy, up(s), font(8 if view == "3000" else 10,
                                                view == "3000"), fill=DIM)
    if view == "3000":
        d.rectangle((0, 0, W, 52), fill=(22, 23, 26))
        text(d, (18, 27), "SHORTCUT", font(20), anchor="lm")
        bot = 414
        d.rectangle((4, 58, 420, bot), fill=(24, 25, 28))
        d.rectangle((428, 58, 796, 104), fill=(24, 25, 28))
        d.rectangle((428, 110, 676, bot), fill=(24, 25, 28))
        d.rectangle((682, 110, 796, bot), fill=(24, 25, 28))
    else:
        d.rectangle((0, 0, W, 50), fill=(22, 23, 26))
        d.line((14, 15, 30, 31), fill=WHITE, width=2)
        d.line((14, 31, 30, 15), fill=WHITE, width=2)
        text(d, (44, 25), "Shortcut", font(19), anchor="lm")
        V.clock(d)
        for k in range(3):
            d.line((774, 17 + k * 7, 792, 17 + k * 7), fill=WHITE, width=2)
        bot = 424
        d.rectangle((428, 56, 796, 102), fill=(26, 27, 30))
        d.rectangle((428, 108, 796, bot), fill=(26, 27, 30))
    # left: our mods as shortcut groups
    L = 14
    cap((L, 66), "Mods")
    seg(d, view, L, 80, ("OFF", "ON"), 1)
    cap((L + 140, 66), "View")
    seg(d, view, L + 140, 80, ("CLASSIC", "3000", "1500X", "CUSTOM"), 1, w=64)
    cap((L, 122), "Beat Jump Beat Value")
    seg(d, view, L, 136, ("1/2", "1", "2", "4", "8", "16", "32", "64"), 5, w=49)
    cap((L, 178), "Quantize Beat Value")
    seg(d, view, L, 192, ("1/8", "1/4", "1/2", "1"), 2, w=49)
    cap((L + 212, 178), "Hot Cue Gate")
    seg(d, view, L + 212, 192, ("OFF", "ON"), 0, w=62)
    cap((L, 234), "Vinyl Brake Length")
    seg(d, view, L, 248, ("0.5X", "1X", "2X", "4X", "8X", "15X"), 2, w=49)
    cap((L, 290), "Phase Meter")
    seg(d, view, L, 304, ("TYPE 1", "TYPE 2"), 0, w=62)
    cap((L + 140, 290), "Hot Cue Colors")
    seg(d, view, L + 140, 304, ("8 COLORS", "A-C\nSTOCK", "ALL\nSTOCK"), 0, w=80)
    cap((L, 346), "Theme")
    tw = 392
    if view == "3000":
        d.rectangle((L, 360, L + tw, 390), fill=(36, 38, 42), outline=(120, 122, 128))
    else:
        d.rectangle((L, 360, L + tw, 390), fill=(46, 48, 52))
    for xa, back in ((L + 14, True), (L + tw - 14, False)):
        pts = ([(xa + 4, 368), (xa + 4, 382), (xa - 4, 375)] if back else
               [(xa - 4, 368), (xa - 4, 382), (xa + 4, 375)])
        d.polygon(pts, fill=WHITE)
    d.rectangle((L + 120, 369, L + 132, 381), fill=(150, 60, 220))
    text(d, (L + 140, 375), up("Neon Purple"), font(13), anchor="lm")
    # right: device + waveform color + my settings
    d.rectangle((436, 64, 470, 98), fill=(20, 60, 140))
    d.rectangle((448, 70, 458, 84), outline=WHITE)
    text(d, (453, 91), "USB", font(8, True), anchor="mm")
    text(d, (482, 81), "Rekordbox stuff", font(16), anchor="lm")
    cap((440, 120), "Waveform Color")
    seg(d, view, 440, 134, ("BLUE", "RGB", "3BAND"), 2, w=66, h=34, icons=wave_icon)
    cap((440, 186), "Waveform Current Position")
    seg(d, view, 440, 200, ("LEFT", "CENTER"), 1, w=66)
    cap((440, 246), "Track Filter")
    seg(d, view, 440, 260, ("OFF", "ON"), 1, w=66)
    if view != "3000":
        cap((440, 306), "Appearance")
        seg(d, view, 440, 320, ("DARK", "LIGHT"), 0, w=66)
    mx = 690 if view == "3000" else 692
    cap((mx, 120), "My Settings")
    for k, lab in enumerate(("LOAD", "SAVE")):
        r = (mx + 6, 138 + k * 46, mx + 92, 172 + k * 46)
        if view == "3000":
            d.rectangle(r, fill=(36, 38, 42), outline=(120, 122, 128))
        else:
            d.rectangle(r, fill=(46, 48, 52))
        text(d, ((r[0] + r[2]) // 2, (r[1] + r[3]) // 2), lab, font(12), anchor="mm")
    if view == "3000":
        strip_3000(d, w6, cues, 95.0, length, bpm, "Am")
    else:
        strip_1500x(d, w6, cues, 95.0, length, bpm, "Am")
    return img


def main_utility(theme="stock"):
    data = track_data()
    out = os.environ.get("XDJ_MOCK_OUT") or os.path.join(os.path.dirname(HERE), "screenshots/view_mockup"); os.makedirs(out, exist_ok=True)
    for view in ("3000", "1500x"):
        for name, fn in (("utility", utility), ("shortcut", shortcut)):
            p = os.path.join(out, f"{view}_{name}_{theme}.png")
            V.theme(fn(view, data), theme).save(p)
            print(p)
