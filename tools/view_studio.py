#!/usr/bin/env python3
"""view_studio.py -- "STUDIO", our own screen for the XDJ-700 (not a copy of
any Pioneer deck). Same live data as the 3000/1500X views; every shape,
colour and font choice here is ours.

Design (800x480, a 7-inch screen read from arm's length in a dark booth):
  * one font family, Outfit (SIL OFL, tools/fonts): Light for the big
    numbers, SemiBold for small labels (tracked-out caps read better small)
  * charcoal surfaces, one accent (teal) for "live / you", violet for the
    lows in the waveform; red only for warnings (last 30 s)
  * four readout tiles a DJ glances at: time, tempo, key, BPM -- big numbers,
    tiny labels; the BPM tile carries the accent
  * waveform: 3 bands overlaid (violet lows, teal mids, white highs), played
    part dimmed, beat grid drawn THROUGH the waveform (bars brighter),
    playhead at one third so you see more of what is coming
  * the 700's touch buttons as one row of real-size pills (>= 30 px tall)

    .venv/bin/python tools/view_studio.py [--theme NAME] [--pos S]
    -> screenshots/view_mockup/studio_<theme>.png
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import view_mockup as V          # noqa: E402

W, H = 800, 480
OUTFIT = os.path.join(HERE, "fonts", "Outfit-VF.ttf")

BG = (11, 12, 16)
PANEL = (21, 23, 29)
PANEL2 = (30, 33, 41)
LINE = (40, 44, 54)
TEXT = (238, 240, 245)
DIM = (139, 144, 160)
FAINT = (88, 93, 108)
TEAL = (25, 211, 197)
VIOLET = (123, 77, 255)
WHITE = (245, 246, 250)
RED = (255, 90, 95)
AMBER = (255, 179, 71)
CUE = [(255, 90, 95), (25, 211, 197), (123, 220, 90), (155, 77, 255),
       (255, 179, 71), (80, 150, 255), (255, 120, 200), (230, 230, 230)]

_F = {}


def F(size, weight=400):
    if V.DECK:
        size = max(size, V.MIN_PX)
    k = (size, weight)
    if k not in _F:
        f = ImageFont.truetype(OUTFIT, size)
        f.set_variation_by_axes([weight])
        f._w = weight
        f._mk = lambda sz, w=weight: _big(sz, w)
        _F[k] = f
    return _F[k]


def _big(size, weight):
    f = ImageFont.truetype(OUTFIT, size)
    f.set_variation_by_axes([weight])
    return f


def T(d, xy, s, f, fill=TEXT, anchor="la", track=0):
    """text; track = extra px between letters (small caps labels)"""
    if not track:
        V.text(d, xy, s, f, fill=fill, anchor=anchor)
        return
    w = sum(d.textlength(c, font=f) for c in s) + track * (len(s) - 1)
    x = xy[0] - (w / 2 if anchor[0] == "m" else w if anchor[0] == "r" else 0)
    for c in s:
        V.text(d, (x, xy[1]), c, f, fill=fill, anchor="l" + anchor[1])
        x += d.textlength(c, font=f) + track


def label(d, xy, s, fill=DIM, anchor="la"):
    T(d, xy, s.upper(), F(9, 600), fill=fill, anchor=anchor, track=1.2)


def tile(d, r, accent=None):
    d.rounded_rectangle(r, radius=10, fill=PANEL)
    if accent:
        d.rounded_rectangle((r[0], r[1], r[0] + 3, r[3]), radius=2, fill=accent)


def pill(d, r, s, on=False, col=TEAL):
    d.rounded_rectangle(r, radius=(r[3] - r[1]) // 2,
                        fill=col if on else PANEL2, outline=None if on else LINE)
    T(d, ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2 + 1), s.upper(), F(10, 600),
      fill=BG if on else TEXT, anchor="mm", track=0.8)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def draw(d, img, w7, w6, beats, cues, title, artist, pos, bpm, key, length=None):
    n7 = len(w7)
    length = length or n7 / 150.0
    rem = max(length - pos, 0.0)

    # ---- header 0..50: deck, cover, title / artist, nav pills -----------
    d.rectangle((0, 0, W, 50), fill=BG)
    d.rounded_rectangle((8, 7, 44, 43), radius=9, fill=TEAL)
    T(d, (26, 21), "2", F(20, 600), fill=BG, anchor="mm")
    T(d, (26, 37), "USB", F(7, 700), fill=BG, anchor="mm")
    art = V.art_square(36)
    m = Image.new("L", (36, 36), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, 35, 35), radius=7, fill=255)
    img.paste(art, (52, 7), m)
    t = title
    while d.textlength(t, font=F(18, 600)) > 300 and len(t) > 4:
        t = t.rstrip("…")[:-1] + "…"
    T(d, (98, 6), t, F(18, 600))
    T(d, (98, 29), artist or "—", F(12, 400), fill=DIM)
    nav = ("BROWSE", "TAG LIST", "INFO", "MENU", "PERFORM")
    x = 788 - (4 * 66 + 80 + 4 * 6)
    for s in nav:
        w = 66 if s != "TAG LIST" else 80
        pill(d, (x, 11, x + w, 39), s)
        x += w + 6

    # ---- beat bar 56..72: bar.beat, beat dots, phrase position ----------
    beat_ms = [b[2] for b in beats]
    k = int(np.searchsorted(beat_ms, pos * 1000.0, side="right")) - 1
    bar, beat = (k // 4 + 1, k % 4 + 1) if k >= 0 else (0, 0)
    label(d, (12, 59), "bar")
    T(d, (40, 64), f"{bar}.{beat}", F(15, 500), anchor="lm")
    for i in range(4):
        cx = 104 + i * 16
        on = i < beat
        d.ellipse((cx - 5, 59, cx + 5, 69), fill=TEAL if on else PANEL2,
                  outline=None if on else LINE)
    ahead = [ms for ms in sorted(cues.values()) if ms / 1000.0 > pos]
    if ahead:
        nb = sum(1 for ms in beat_ms if pos * 1000 < ms <= ahead[0])
        label(d, (788, 59), f"next cue in {nb // 4}.{nb % 4} bars", anchor="ra")

    # ---- waveform 78..292 -------------------------------------------------
    y0, y1 = 78, 292
    cy, half = (y0 + y1) // 2, (y1 - y0) // 2 - 6
    play_x = 266
    ppx = 1.4
    cur = pos * 150.0
    xs = np.arange(W)
    idx = (cur + (xs - play_x) * ppx).astype(int)
    ok = (idx >= 0) & (idx < n7)
    e = np.zeros((W, 3))
    e[ok] = w7[idx[ok]]
    cols_now = (VIOLET, TEAL, WHITE)
    for x in range(W):
        if not ok[x]:
            continue
        played = x < play_x
        for v, colr in zip(V.layers(e[x]), cols_now):
            hh = int(v * half * 0.82)
            if hh > 0:
                c = mix(BG, colr, 0.42) if played else colr
                d.line((x, cy - hh, x, cy + hh), fill=c)
    for bn, _bpm, ms in beats:                       # grid through the wave
        x = play_x + (ms / 1000.0 * 150 - cur) / ppx
        if 0 <= x < W:
            if bn == 1:
                d.line((x, y0, x, y0 + 8), fill=TEXT)
                d.line((x, y1 - 8, x, y1), fill=TEXT)
            else:
                d.line((x, y0, x, y0 + 4), fill=FAINT)
                d.line((x, y1 - 4, x, y1), fill=FAINT)
    for num, ms in sorted(cues.items()):
        x = play_x + (ms / 1000.0 * 150 - cur) / ppx
        if 0 <= x < W:
            col = CUE[(num - 1) % 8]
            d.line((x, y0 + 12, x, y1), fill=col)
            d.rounded_rectangle((x, y0 + 10, x + 16, y0 + 26), radius=4, fill=col)
            T(d, (x + 8, y0 + 18), "ABCDEFGH"[num - 1], F(10, 700), fill=BG, anchor="mm")
    for r, a in ((4, 0.18), (2, 0.4)):                # playhead with a soft glow
        d.rectangle((play_x - r, y0, play_x + r, y1), fill=mix(BG, TEAL, a))
    d.rectangle((play_x - 1, y0 - 2, play_x + 1, y1 + 2), fill=WHITE)

    # ---- readout tiles 300..384 ------------------------------------------
    ty0, ty1 = 300, 384
    warn = rem < 30
    tile(d, (8, ty0, 290, ty1), RED if warn else TEAL)
    label(d, (20, ty0 + 9), "remaining")
    big = f"{int(rem // 60):02d}:{int(rem % 60):02d}"
    fb = F(48, 300)
    T(d, (18, ty1 - 14), big, fb, fill=RED if warn else TEXT, anchor="ls")
    bw = V.text_width(d, big, fb)
    T(d, (20 + bw, ty1 - 14), f".{int(rem % 1 * 10)}", F(24, 300),
      fill=RED if warn else DIM, anchor="ls")
    frac = min(pos / length, 1.0) if length else 0
    d.rounded_rectangle((20, ty1 - 8, 278, ty1 - 5), radius=2, fill=PANEL2)
    d.rounded_rectangle((20, ty1 - 8, 20 + int(258 * frac), ty1 - 5), radius=2,
                        fill=RED if warn else TEAL)

    tile(d, (298, ty0, 470, ty1))
    label(d, (310, ty0 + 9), "tempo")
    pill(d, (360, ty0 + 6, 404, ty0 + 24), "MT", on=True, col=AMBER)
    pill(d, (410, ty0 + 6, 460, ty0 + 24), "±10")
    T(d, (310, ty1 - 14), "+0.00", F(34, 300), anchor="ls")
    T(d, (310 + V.text_width(d, "+0.00", F(34, 300)) + 3, ty1 - 14), "%", F(15, 400),
      fill=DIM, anchor="ls")

    tile(d, (478, ty0, 590, ty1))
    label(d, (490, ty0 + 9), "key")
    T(d, (490, ty1 - 14), key or "—", F(34, 300), anchor="ls")
    cam = camelot(key)
    if cam:
        d.rounded_rectangle((544, ty0 + 6, 582, ty0 + 24), radius=9, fill=PANEL2, outline=LINE)
        T(d, (563, ty0 + 16), cam, F(10, 600), anchor="mm")

    tile(d, (598, ty0, 792, ty1), TEAL)
    label(d, (610, ty0 + 9), "bpm", fill=TEAL)
    pill(d, (712, ty0 + 6, 782, ty0 + 24), "master", on=True)
    bs = f"{bpm:.1f}"
    T(d, (742, ty1 - 14), bs[:-2], F(48, 300), fill=TEAL, anchor="rs")
    T(d, (744, ty1 - 14), bs[-2:], F(24, 300), fill=TEAL, anchor="ls")

    # ---- overview 392..436 -----------------------------------------------
    ox0, ox1, ob, oh = 12, 788, 432, 34
    d.rounded_rectangle((8, 390, 792, 440), radius=8, fill=PANEL)
    span = ox1 - ox0
    n6 = len(w6)
    play_ox = ox0 + frac * span
    lo, mi, hi = w6[:, 2], w6[:, 0] * 0.45, w6[:, 1] * 0.25
    nt = max(float(np.percentile(lo + mi + hi, 98)), 1.0)
    for x in range(ox0, ox1):
        i = min(int((x - ox0) / span * n6), n6 - 1)
        y = ob
        for v, colr in ((lo[i], VIOLET), (mi[i], TEAL), (hi[i], WHITE)):
            y2 = max(ob - oh, y - v / nt * oh)
            if y - y2 >= 0.5:
                c = mix(PANEL, colr, 0.45) if x < play_ox else colr
                d.line((x, round(y2), x, round(y)), fill=c)
            y = y2
    for mnt in range(1, int(length // 60) + 1):
        x = ox0 + mnt * 60 / length * span
        d.line((x, ob + 2, x, ob + 5), fill=FAINT)
    for num, ms in sorted(cues.items()):
        x = ox0 + ms / 1000.0 / length * span
        d.rounded_rectangle((x - 1, 393, x + 1, ob), radius=1, fill=CUE[(num - 1) % 8])
    d.rectangle((play_ox - 1, 392, play_ox + 1, 438), fill=WHITE)

    # ---- touch row 446..474 ----------------------------------------------
    row = (("vinyl brake", False, TEAL), ("slip", False, TEAL), ("quantize", True, RED),
           ("sync", False, TEAL), ("master", True, TEAL))
    x, w = 8, 150
    for s, on, col in row:
        pill(d, (x, 446, x + w, 474), s, on=on, col=col)
        x += w + 8


def camelot(key):
    mins = ["Abm", "Ebm", "Bbm", "Fm", "Cm", "Gm", "Dm", "Am", "Em", "Bm", "F#m", "Dbm"]
    majs = ["B", "F#", "Db", "Ab", "Eb", "Bb", "F", "C", "G", "D", "A", "E"]
    alias = {"G#m": "Abm", "D#m": "Ebm", "A#m": "Bbm", "C#m": "Dbm", "Gb": "F#", "C#": "Db",
             "G#": "Ab", "D#": "Eb", "A#": "Bb", "Gbm": "F#m"}
    k = alias.get(key, key)
    if k in mins:
        return f"{mins.index(k) + 1}A"
    if k in majs:
        return f"{majs.index(k) + 1}B"
    return ""


def render(w7, w6, beats, cues, title, artist, pos, bpm, key, theme="stock"):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    draw(d, img, w7, w6, beats, cues, title, artist, pos, bpm, key)
    return V.theme(img, theme)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir", nargs="?", default=V.DEF_DIR)
    ap.add_argument("--pos", type=float, default=-1.0)
    ap.add_argument("--theme", default="stock")
    ap.add_argument("--key", default="Am")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(HERE), "screenshots/view_mockup"))
    a = ap.parse_args()
    w7, w6, beats, cues, path = V.load(a.dir)
    base = os.path.splitext(os.path.basename(path or "track"))[0]
    artist, _, title = base.partition(" - ")
    title = (title or base).replace("(Avi", "(Avicii Edit)") if "(Avi" in (title or base) and not (title or base).endswith(")") else (title or base)
    V.set_track(w7, w6)
    if a.pos < 0:
        lo = np.convolve(w7[:, 2], np.ones(1200) / 1200, "valid")
        a.pos = float(np.argmax(lo)) / 150.0 + 1.0
    img = render(w7, w6, beats, cues, title, artist, a.pos, beats[0][1] / 100.0, a.key, a.theme)
    os.makedirs(a.out, exist_ok=True)
    p = os.path.join(a.out, f"studio_{a.theme}.png")
    img.save(p)
    img.resize((W * 2, H * 2), Image.LANCZOS).save(p.replace(".png", "_2x.png"))
    print(p)


if __name__ == "__main__":
    main()
