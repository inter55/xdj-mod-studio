#!/usr/bin/env python3
"""view_mockup.py -- Mac-only mock-up of a CDJ-3000-style main screen at the
XDJ-700's 800x480, drawn from a real track's own rekordbox analysis (PWV7
3-band detail, PWV6 3-band overview, PQTZ beat grid, hot cues).

Nothing here runs on the deck and no firmware or Pioneer artwork is used:
every pixel is drawn by this script (layout from the 3000 manual, see
docs/THEME_MODES.md). Colour themes go through mods/themes.map_colours,
the same transform the deck themes use.

  .venv/bin/python tools/view_mockup.py [ANLZ_DIR] [--pos SEC] [--theme NAME]
  -> screenshots/view_mockup/3000_<theme>.png (+ a 2x zoom copy)
"""
import argparse
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, ROOT]
import make_3band as M3          # noqa: E402
import anlz_cues as AC           # noqa: E402

STICK = os.path.expanduser("~/Downloads/Rekordbox stuff")
DEF_DIR = "demo"               # drawn music (demo_song): needs no library and no font of the Mac
W, H = 800, 480

HN = "/System/Library/Fonts/HelveticaNeue.ttc"
AV = "/System/Library/Fonts/Avenir Next.ttc"
# (file, bold, light, regular) face indices; the 1500X uses a rounder face
LG = "/System/Library/Fonts/LucidaGrande.ttc"
# UI font: League Spartan (SIL OFL 1.1, tools/fonts/) -- the free lookalike
# of MTT Roma, the user's choice (2026-12-07), which matches the real decks'
# title font. Free, so it can ship on the deck. Variable font: weights 300
# (light) / 400 / 500 (bold). MTT Roma (commercial) is used instead when
# XDJ_MOCK_FONT=roma and it is in ~/Downloads/mttroma-1.
FREEFONT = os.path.join(ROOT, "tools/fonts/LeagueSpartan-VF.ttf")
ROMA = os.path.expanduser("~/Downloads/mttroma-1/MTTRoma-%s.ttf")
USE_ROMA = (os.environ.get("XDJ_MOCK_FONT") == "roma"
            and os.path.exists(ROMA % "Regular"))
HAVE_ROMA = USE_ROMA or os.path.exists(FREEFONT)   # "our UI font is active"
_VF = {}


def ui_font(size, weight):
    if USE_ROMA:
        return ImageFont.truetype(ROMA % {300: "Light", 500: "Medium"}.get(
            weight, "Regular"), size)
    k = (size, weight)
    if k not in _VF:
        f = ImageFont.truetype(FREEFONT, size)
        f.set_variation_by_axes([weight])
        f._w = weight
        _VF[k] = f
    return _VF[k]


FONTS = {"3000": (HN, 1, 7, 0), "1500x": (HN, 10, 7, 0)}
FONTSET = ["3000"]


def tfont(size, bold=False):
    """track title / info line font"""
    if HAVE_ROMA:
        return ui_font(size, 500 if bold else 400)
    return ImageFont.truetype(LG, size, index=1 if bold else 0)


def font(size, bold=False, light=False):
    if DECK:
        size = max(size, MIN_PX)
        light = light and size >= 16        # thin strokes vanish when small
    if HAVE_ROMA:
        return ui_font(size, 500 if bold else 300 if light else 400)
    f, ib, il, ir = FONTS[FONTSET[0]]
    idx = ib if bold else (il if light else ir)
    try:
        return ImageFont.truetype(f, size, index=idx)
    except OSError:
        return ImageFont.truetype(f, size)


# ---- colours (3000 look, sampled by eye from the manual pictures) --------
BG = (0, 0, 0)
PANEL = (28, 30, 34)
TAB = (52, 55, 60)
EDGE = (90, 94, 100)
DIM = (178, 180, 186)
WHITE = (240, 240, 240)
BLUE = (20, 110, 230)          # device icon / selection blue
ORANGE = (240, 120, 30)
RED = (220, 40, 40)
LOW = (24, 96, 222)             # 3-band: lows = outer blue
MID = (226, 140, 40)            #          mids = amber
HIGH = (245, 240, 225)          #          highs = white core
CUECOL = [(220, 40, 40), (40, 170, 220), (60, 200, 60), (150, 60, 220),
          (40, 200, 120), (240, 120, 30), (30, 60, 220), (230, 200, 30)]


def sections(b):
    return {t: b[o:o + ln] for t, o, ln in M3.sections(b)}


def body(sec):
    h = struct.unpack(">I", sec[4:8])[0]
    return sec[h:]


def demo_song():
    """a made-up 5:00 house track at 128 BPM, as rekordbox would analyse it
    (PWV7 150/s and PWV6 entries = mid, high, low)"""
    n = 150 * 300
    rng = np.random.default_rng(7)
    t = np.arange(n) / 150.0
    beat = t * 128 / 60
    bar = beat / 4
    ph = beat % 1.0
    # (until bar, kick, bass, mids, highs)
    plan = [(16, .9, 0, .12, .55), (32, .9, .45, .3, .7), (40, 0, .1, .6, .35), (48, .35, .25, .8, .75),
            (80, 1, .75, .8, .9), (96, 0, .08, .7, .3), (104, .4, .2, .85, .8), (136, 1, .7, .9, 1),
            (152, .9, .45, .3, .7), (999, .85, 0, .1, .5)]
    lev = np.zeros((n, 4))
    a = 0
    for z, *v in plan:
        k = (bar >= a) & (bar < z)
        lev[k] = v
        a = z
    kick = np.exp(-ph * 7)
    off = np.exp(-((ph - .5) % 1.0) * 5) * (((ph - .5) % 1.0) < .5)
    six = np.exp(-((beat * 2) % 1.0) * 3.2)
    clap = np.exp(-ph * 9) * (np.floor(beat) % 2 == 1)
    chord = .55 + .45 * np.sin(beat * np.pi / 4) ** 2
    noise = rng.uniform(.75, 1.0, (n, 3))
    low = np.maximum(lev[:, 0] * kick, lev[:, 1] * off * .8)
    mid = np.maximum(lev[:, 2] * chord * (.55 + .45 * off), .5 * lev[:, 0] * clap)
    high = np.maximum(lev[:, 3] * six * .42, lev[:, 0] * clap * .8)
    w7 = np.stack([mid * 96, high * 108, low * 127], 1) * noise
    w7 = np.clip(w7, 0, 127).round()
    w6 = .62 * np.stack([w7[i * n // 1200:(i + 1) * n // 1200].max(0) * .55
                   + w7[i * n // 1200:(i + 1) * n // 1200].mean(0) * .6 for i in range(1200)]).round()
    beats = [(i % 4 + 1, 12800, round(i * 60000 / 128)) for i in range(int(300 * 128 / 60))]
    TRACK_PATH[0] = None
    return w7, np.clip(w6, 0, 127), beats, {1: 0, 2: 60000, 3: 90000}, "The Examples - Midnight Drive"


def load(d):
    if d == "demo":
        return demo_song()
    dat = open(os.path.join(d, "ANLZ0000.DAT"), "rb").read()
    ext = open(os.path.join(d, "ANLZ0000.EXT"), "rb").read()
    ex2 = open(os.path.join(d, "ANLZ0000.2EX"), "rb").read()
    s2 = sections(ex2)
    w7 = np.frombuffer(body(s2[b"PWV7"]), np.uint8).reshape(-1, 3).astype(float)
    w6 = np.frombuffer(body(s2[b"PWV6"]), np.uint8).reshape(-1, 3).astype(float)
    q = M3.section_entries(dat, b"PQTZ")
    beats = [struct.unpack(">HHI", q[i:i + 8]) for i in range(0, len(q) - 7, 8)]
    cues = AC.read_cues(ext) or AC.read_cues(dat)
    path = M3.track_path(STICK, d)
    TRACK_PATH[0] = path
    return w7, w6, beats, cues, path


_ART = {}


def artwork(path, size):
    """the track's own cover (embedded picture via ffmpeg), resized to the
    title-bar square; None when the file has none"""
    import io
    import subprocess
    if path not in _ART:
        im = None
        try:
            b = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-an", "-frames:v", "1",
                                "-f", "image2pipe", "-c:v", "png", "-"],
                               capture_output=True, timeout=30).stdout
            if b:
                im = Image.open(io.BytesIO(b)).convert("RGB")
        except Exception:
            im = None
        _ART[path] = im
    im = _ART[path]
    return im.resize((size, size), Image.LANCZOS) if im else None


def note(d, cx, cy, z, col=(150, 152, 158)):
    """a music note, drawn (no font needed)"""
    a = z / 24
    d.ellipse((cx - 7 * a, cy + 3 * a, cx, cy + 9 * a), fill=col)
    d.rectangle((cx - 2 * a, cy - 9 * a, cx, cy + 6 * a), fill=col)
    d.polygon([(cx, cy - 9 * a), (cx + 7 * a, cy - 4 * a), (cx + 7 * a, cy), (cx, cy - 5 * a)], fill=col)


def art_square(size):
    a = artwork(TRACK_PATH[0], size) if TRACK_PATH[0] else None
    if a:
        return a
    art = Image.new("RGB", (size, size), (60, 62, 66))     # no cover: plain tile
    note(ImageDraw.Draw(art), size / 2, size / 2, size / 2)
    return art


TRACK_PATH = [None]


PSSI_MASK = bytes.fromhex("CBE1EEFAE5EEADEEE9D2E9EBE1E9F3E8E9F4E1")


def phrases(d):
    """rekordbox phrase analysis (PSSI in the .EXT) -> (mood, end_beat,
    [(start_beat, label)]). Newer rekordbox XOR-masks the body (mask + entry
    count, per Deep Symmetry's ANLZ notes); unmasked files are read as is."""
    if d == "demo":
        return 1, 640, [(0, "INTRO"), (128, "UP"), (160, "DOWN"), (192, "CHORUS"), (320, "DOWN"),
                        (416, "CHORUS"), (544, "OUTRO")]
    try:
        b = open(os.path.join(d, "ANLZ0000.EXT"), "rb").read()
    except OSError:
        return None
    sec = sections(b).get(b"PSSI")
    if not sec:
        return None
    n = struct.unpack(">H", sec[16:18])[0]
    raw = sec[18:]
    for body_ in (raw, bytes(x ^ ((PSSI_MASK[i % 19] + n) & 0xFF)
                             for i, x in enumerate(raw))):
        mood = struct.unpack(">H", body_[0:2])[0]
        if mood in (1, 2, 3):
            break
    else:
        return None
    end = struct.unpack(">H", body_[8:10])[0]
    names = {1: {1: "INTRO", 2: "UP", 3: "DOWN", 5: "CHORUS", 6: "OUTRO"},
             2: {1: "INTRO", 2: "VERSE 1", 3: "VERSE 2", 4: "VERSE 3",
                 5: "VERSE 4", 6: "VERSE 5", 7: "VERSE 6", 8: "BRIDGE",
                 9: "CHORUS", 10: "OUTRO"},
             3: {1: "INTRO", 2: "VERSE 1", 3: "VERSE 1", 4: "VERSE 1",
                 5: "VERSE 2", 6: "VERSE 2", 7: "VERSE 2", 8: "BRIDGE",
                 9: "CHORUS", 10: "OUTRO"}}[mood]
    out = []
    for i in range(n):
        _, beat, kind = struct.unpack(">HHH", body_[14 + i * 24:20 + i * 24])
        out.append((beat, names.get(kind, "?")))
    return mood, end, out


PHRASECOL = {"INTRO": (205, 55, 60), "UP": (95, 100, 215), "DOWN": (215, 195, 70),
             "CHORUS": (80, 185, 95), "OUTRO": (110, 130, 175),
             "BRIDGE": (215, 195, 70)}


def phrase_col(lab):
    return PHRASECOL.get(lab, (90, 105, 220) if lab.startswith("VERSE")
                         else (120, 120, 120))


def bands(e):
    """PWV6/7 entry bytes are (mid, high, low) -> stacked heights (0..1):
    core = lows, + mids, + highs (same weights as the deck's 3-band cave)."""
    mid, high, low = e[..., 0], e[..., 1], e[..., 2]
    a = low * 0.49
    b = a + mid * 0.32
    c = b + high * 0.25
    return a, b, c


# Pioneer-style 3-band: three overlaid layers, each with its own height
# (lows drawn first and tallest, then mids, highs on top) -- not stacked.
NOW = (LOW, MID, HIGH)
PAST = NOW          # played side: the same colours (2026-12-23: on a deck "the blue disappears" when it turned orange)
GAIN = (1.0, 0.72, 0.26)                          # low, mid, high
NORM = [115.0, 115.0, 115.0]                      # set per track in main()
NORM6 = [115.0, 115.0, 115.0]                     # overview (PWV6)


def layers(e, norm=NORM):
    """one PWV6/7 entry (mid, high, low) -> (low, mid, high) heights 0..1,
    each band scaled to its own loud level in this track"""
    mid, high, low = e[0], e[1], e[2]
    return [min(1.0, v / n * g) for v, n, g in zip((low, mid, high), norm, GAIN)]


# waveform colour style for the preview: "3band" (default), "blue", "rgb",
# or ("custom", (r, g, b)) -- same choice as the Look page's Waveform row
WAVE = ["3band"]
STOCK_BLUE = (32, 120, 236)


P5 = [None]          # the track's own rekordbox RGB (PWV5 u16 array, 150/s) or None


def load_pwv5(d):
    """PWV5 entries of an ANLZ folder's .EXT, or None"""
    try:
        b = open(os.path.join(d, "ANLZ0000.EXT"), "rb").read()
        o = int.from_bytes(b[4:8], "big")
        while o + 12 <= len(b):
            hl, ln = int.from_bytes(b[o + 4:o + 8], "big"), int.from_bytes(b[o + 8:o + 12], "big")
            if b[o:o + 4] == b"PWV5" and ln > hl:
                return np.frombuffer(b[o + hl:o + ln], ">u2")
            if ln <= 0:
                break
            o += ln
    except OSError:
        pass
    return None


def mono_col(e, past=False, frac=None):
    """colour of one entry (mid, high, low) when the style is not 3-band;
    frac = where in the track (0..1): RGB then uses the track's own colours"""
    st = WAVE[0]
    p5 = P5[0]
    if st == "rgb" and p5 is not None and frac is not None and len(p5):
        w = int(p5[min(int(frac * len(p5)), len(p5) - 1)])
        c = tuple(min(255, ((w >> sh) & 7) * 255 // 7) for sh in (13, 10, 7))
        if max(c) < 60:
            c = (60, 60, 60)
    elif st == "rgb":                     # estimate: lows red, mids green, highs blue
        mid, high, low = e[0], e[1], e[2]
        v = (min(low / NORM[0], 1.0), min(mid / NORM[1], 1.0), min(high / NORM[2], 1.0))
        m = max(max(v), 1e-6)
        c = tuple(int(40 + 215 * q / m) for q in v)
    elif isinstance(st, tuple):
        c = st[1]
    else:
        c = STOCK_BLUE
    if past:
        c = tuple(int(q * 0.5) for q in c)
    return c


def mono_h(e):
    """0..1 height of one entry for the one-colour styles"""
    return max(layers(e))


def shape(v, peak):
    """0..1 height, linear like the deck; `peak` is a high percentile of
    the whole track so the loudest parts fill the strip."""
    return np.clip(v / peak, 0, 1)


# The decks' 0 is a tall oval as wide as the other digits. Narrow ours to
# match the 8: MTT Roma's 0 is 35 % wider than its 8 (needs 0.74),
# League Spartan's only 7 % (0.93) -- measured, user 2026-12-07.
ZERO_SQUEEZE = 0.74 if USE_ROMA else 0.93


def text_width(d, s, f):
    if not (HAVE_ROMA and "0" in s):
        return d.textlength(s, font=f)
    return sum(d.textlength(c, font=f) * (ZERO_SQUEEZE if c == "0" else 1.0)
               for c in s)


def text(d, xy, s, f, fill=WHITE, anchor="la"):
    """draw text; with MTT Roma every '0' is drawn narrower (user 2026-12-07:
    'the font is perfect, just the 0 is too wide')"""
    if getattr(f, "_w", None) and not getattr(d, "_mask", False):
        # draw at 4x and shrink: pixel-snapped outlines at small sizes gave
        # uneven letter gaps ("SY NC"); the deck build uses pre-rendered
        # glyphs with true advances, which is what this matches
        im = d._image
        x0, y0, x1, y1 = d.textbbox(xy, s, font=f, anchor=anchor)
        x0, y0 = int(x0) - 6, int(y0) - 6
        x1, y1 = int(x1) + 7, int(y1) + 7
        f4 = f._mk(f.size * 4) if hasattr(f, "_mk") else ui_font(f.size * 4, f._w)
        m = Image.new("L", ((x1 - x0) * 4, (y1 - y0) * 4), 0)
        md = ImageDraw.Draw(m)
        md._mask = True
        text(md, ((xy[0] - x0) * 4, (xy[1] - y0) * 4), s, f4, fill=255, anchor=anchor)
        m = m.resize((x1 - x0, y1 - y0), Image.BOX)
        if DECK:
            m = m.point(lambda v: min(255, (v + 42) // 85 * 85))
        im.paste(Image.new("RGB", m.size, fill), (x0, y0), m)
        return
    if DECK and not getattr(d, "_mask", False):
        # the deck's font engine blends with 4 coverage levels (2-bit, like
        # the 1000MK2 font it can run): draw the text as a mask, cut the
        # mask to 0/85/170/255, then paint the colour through it
        im = d._image
        m = Image.new("L", im.size, 0)
        md = ImageDraw.Draw(m)
        md._mask = True
        text(md, xy, s, f, fill=255, anchor=anchor)
        m = m.point(lambda v: min(255, (v + 42) // 85 * 85))
        im.paste(Image.new("RGB", im.size, fill), (0, 0), m)
        return
    if not (HAVE_ROMA and "0" in s):
        d.text(xy, s, font=f, fill=fill, anchor=anchor)
        return
    h, v = anchor[0], anchor[1]
    total = text_width(d, s, f)
    x = xy[0] - (total / 2 if h == "m" else total if h == "r" else 0)
    y = xy[1]
    for c in s:
        w = d.textlength(c, font=f)
        if c != "0":
            d.text((x, y), c, font=f, fill=fill, anchor="l" + v)
            x += w
            continue
        # render the 0 on its own layer, squeeze it horizontally, paste
        sz = int(f.size * 2) + 8
        lay = Image.new("L", (sz, sz), 0)
        ImageDraw.Draw(lay).text((4, sz // 2), c, font=f, fill=255, anchor="l" + v)
        nw = max(1, int(round(sz * ZERO_SQUEEZE)))
        lay = lay.resize((nw, sz), Image.LANCZOS)
        ox = int(round(x - 4 * ZERO_SQUEEZE))
        oy = int(round(y - sz // 2))
        col = Image.new(d._image.mode, (nw, sz), fill)
        d._image.paste(col, (ox, oy), lay)
        x += w * ZERO_SQUEEZE


def lines(d, xy, s, f, fill=WHITE, gap=4):
    """centred multi-line label (tab captions like TAG / LIST): each line on
    its own, line pitch = cap height + gap, so the lines never touch"""
    ls = s.split("\n")
    b = f.getbbox("H")
    pitch = (b[3] - b[1]) + gap
    y0 = xy[1] - pitch * (len(ls) - 1) / 2.0
    for i, ln in enumerate(ls):
        text(d, (xy[0], y0 + i * pitch), ln, f, fill=fill, anchor="mm")


def clock(d, right=764, base=32):
    """1500X status-bar clock, one line like the real deck ("4:50PM": big
    hour:minute, small AM/PM on the same baseline). Shows the time now
    (the computer's clock here; on the deck, its own clock)."""
    import time
    t = time.localtime()
    hm = f"{(t.tm_hour % 12) or 12}:{t.tm_min:02d}"
    ap = "AM" if t.tm_hour < 12 else "PM"
    fa, fh = font(9, True), font(16)
    wa = text_width(d, ap, fa)
    text(d, (right, base), ap, fa, fill=DIM, anchor="rs")
    text(d, (right - wa - 2, base), hm, fh, anchor="rs")


def box(d, r, outline=EDGE, fill=None, w=1):
    d.rectangle(r, outline=outline, fill=fill, width=w)


def draw(d, img, w7, w6, beats, cues, title, artist, pos, bpm, key, panel=None):
    """Layout measured on real 3000 screenshots scaled to 800x480 (the 3000
    is 16:9; the 700 is 5:3, so heights stretch ~7 %)."""
    n7 = len(w7)
    length = n7 / 150.0
    # ---- top bar: y 0..60 ------------------------------------------------
    d.rectangle((0, 0, W, 60), fill=PANEL)
    d.rectangle((0, 0, 60, 60), fill=BLUE)
    d.rectangle((1, 1, 13, 14), fill=BG, outline=DIM)
    text(d, (7, 8), "2", font(10, True), anchor="mm")
    d.rectangle((24, 9, 36, 25), outline=WHITE, width=1)          # stick glyph
    d.rectangle((27, 5, 33, 9), outline=WHITE, width=1)
    text(d, (30, 43), "USB", font(12, True), anchor="mm")
    art = art_square(40)
    img.paste(art, (67, 10))
    t = title                            # cut long titles before the tabs
    while d.textlength(t, font=tfont(21)) > 290 and len(t) > 4:
        t = t.rstrip("…")[:-1] + "…"
    note(d, 124, 18, 18, WHITE)
    text(d, (134, 6), t, tfont(21))
    text(d, (135, 34), f"{int(length // 60):02d}:{int(length % 60):02d}    "
         f"{bpm:.1f}    {key}", tfont(17))
    # 700 view: the 700's own touch buttons take the 3000's tab spot (the
    # 3000 has physical buttons for these); BEAT LOOP / KEY SHIFT / BEAT
    # JUMP live inside PERFORM.
    tabs = ("BROWSE", "TAG\nLIST", "INFO", "MENU", "PERFORM")
    tw, gap, right = 66, 5, 792
    x_first = right - len(tabs) * tw - (len(tabs) - 1) * gap
    for i, lab in enumerate(tabs):
        x0 = x_first + i * (tw + gap)
        d.rectangle((x0, 2, x0 + tw, 58), fill=TAB)
        lines(d, (x0 + tw // 2, 28), lab, font(11, True))
        d.line((x0 + 20, 54, x0 + tw - 20, 54), fill=DIM, width=2)
    # the title line stops before the tabs (long titles are cut with ...)
    d.rectangle((x_first - 8, 0, x_first - 1, 60), fill=PANEL)

    # ---- phase rows: orange y 86, blue y 107 -----------------------------
    play_x = 218                                   # WAVEFORM POSITION = LEFT
    ppx = 1.5                                      # PWV7 entries per pixel
    cur = pos * 150.0
    beat_ms = [b[2] for b in beats]
    ahead = [ms for ms in sorted(cues.values()) if ms / 1000.0 > pos]
    if ahead:
        nb = sum(1 for ms in beat_ms if pos * 1000 < ms <= ahead[0])
        cd = f"{nb // 4:02d}.{nb % 4 + 1}"
    else:
        cd = "--.-"
    for y, col, s in ((86, ORANGE, cd), (107, LOW, "--.-")):
        text(d, (100, y), s, font(12), fill=col, anchor="lm")
        text(d, (134, y + 1), "Bars", font(7), fill=col, anchor="lm")
        d.line((168, y, 630, y), fill=col, width=2)
        for k in range(-1, 10):                    # beats, fixed phase ruler
            x = play_x + k * 48
            if 168 <= x <= 630:
                c = RED if k % 4 == 0 else DIM
                d.line((x, y, x, y + (6 if y == 107 else -6)), fill=c,
                       width=2 if k % 4 == 0 else 1)
    d.line((play_x, 76, play_x, 118), fill=WHITE, width=2)

    # ---- enlarged waveform: centre y 205, half 50 ------------------------
    # panel = callback(d, y0, y1): pads under a shorter waveform (3000 BEAT
    # JUMP / BEAT LOOP screen layout, user_refs/2.png)
    G = (dict(cy=170, half=34, t1=126, t2=208, cue=134, ph0=120, ph1=208, zoom=219)
         if panel else
         dict(cy=205, half=50, t1=142, t2=279, cue=150, ph0=135, ph1=285, zoom=296))
    cy, half = G['cy'], G['half']
    xs = np.arange(W)
    idx = (cur + (xs - play_x) * ppx).astype(int)
    ok = (idx >= 0) & (idx < n7)
    e = np.zeros((W, 3))
    e[ok] = w7[idx[ok]]
    for x in range(W):
        if not ok[x]:
            continue
        if WAVE[0] != "3band":
            hh = int(mono_h(e[x]) * half)
            if hh > 0:
                d.line((x, cy - hh, x, cy + hh), fill=mono_col(e[x], x < play_x, idx[x] / max(n7, 1)))
            continue
        cols = PAST if x < play_x else NOW
        for v, colr in zip(layers(e[x]), cols):
            hh = int(v * half)
            if hh > 0:
                d.line((x, cy - hh, x, cy + hh), fill=colr)
    for bn, bpmv, ms in beats:                     # beat ticks y 145 / 282
        x = play_x + (ms / 1000.0 * 150 - cur) / ppx
        if 0 <= x < W:
            colr = RED if bn == 1 else DIM
            d.line((x, G['t1'], x, G['t1'] + 6), fill=colr)
            d.line((x, G['t2'], x, G['t2'] + 6), fill=colr)
    for num, ms in sorted(cues.items()):           # hot cue flags
        x = play_x + (ms / 1000.0 * 150 - cur) / ppx
        if 0 <= x < W:
            col = CUECOL[(num - 1) % 8]
            d.rectangle((x - 6, G['cue'], x + 6, G['cue'] + 12), fill=col)
            text(d, (x, G['cue'] + 6), "ABCDEFGH"[num - 1], font(9, True), anchor="mm")
    d.line((play_x, G['ph0'], play_x, G['ph1']), fill=WHITE, width=2)
    d.polygon([(play_x - 5, G['ph1'] + 7), (play_x + 5, G['ph1'] + 7), (play_x, G['ph1'])], fill=ORANGE)
    z = G['zoom']
    d.rectangle((718, z, 752, z + 11), outline=BLUE)
    text(d, (735, z + 6), "ZOOM", font(8, True), fill=WHITE, anchor="mm")
    text(d, (756, z + 6), "– GRID", font(8), fill=DIM, anchor="lm")
    if panel:
        panel(d, 234, 318)

    # ---- info row: y 322..382 --------------------------------------------
    box(d, (12, 323, 67, 380), outline=WHITE)
    text(d, (40, 328), "PLAYER", font(8, True), fill=DIM, anchor="ma")
    text(d, (40, 360), "2", font(30, light=True), anchor="mm")
    text(d, (122, 330), "TRACK", font(8, True), fill=DIM, anchor="ma")
    text(d, (122, 358), "02", font(30, light=True), anchor="mm")
    box(d, (176, 330, 238, 348), outline=RED)
    text(d, (207, 339), "A.HOT CUE", font(8, True), fill=RED, anchor="mm")
    box(d, (176, 355, 238, 373), outline=WHITE)
    text(d, (207, 364), "AUTO CUE", font(8, True), anchor="mm")
    rem = max(length - pos, 0)
    text(d, (277, 327), "REMAIN", font(8, True), fill=DIM)
    big = f"{int(rem // 60):02d}:{int(rem % 60):02d}"
    fb = font(46, light=True)
    text(d, (273, 377), big, fb, anchor="ls")
    bw = text_width(d, big, fb)
    text(d, (275 + bw, 377), f".{int(rem % 1 * 1000):03d}", font(24, light=True),
         anchor="ls")
    text(d, (420, 327), "SINGLE", font(8, True), fill=DIM)
    text(d, (527, 327), "TEMPO", font(8, True), fill=DIM)
    d.rectangle((590, 325, 640, 342), fill=WHITE)
    text(d, (615, 334), "±10", font(11, True), fill=BG, anchor="mm")
    text(d, (630, 377), "+0.00", font(32, light=True), anchor="rs")
    text(d, (632, 377), "%", font(11), anchor="ls")
    box(d, (670, 324, 792, 382), outline=ORANGE, w=1)
    text(d, (677, 328), "BPM", font(8, True), fill=ORANGE)
    d.rectangle((747, 326, 790, 337), fill=ORANGE)
    text(d, (768, 332), "MASTER", font(8, True), fill=BG, anchor="mm")
    bs = f"{bpm:.1f}"
    text(d, (764, 377), bs[:-2], font(40, light=True), fill=ORANGE, anchor="rs")
    text(d, (765, 377), bs[-2:], font(22, light=True), fill=ORANGE, anchor="ls")

    # ---- bottom row: y 388..470 ------------------------------------------
    box(d, (12, 388, 67, 421), outline=RED)
    text(d, (40, 392), "QUANTIZE", font(7, True), fill=RED, anchor="ma")
    text(d, (40, 410), "1/2", font(15), fill=RED, anchor="mm")
    box(d, (12, 428, 67, 466), outline=WHITE)
    text(d, (40, 432), "BEAT JUMP", font(7, True), fill=DIM, anchor="ma")
    text(d, (40, 453), "16", font(16), anchor="mm")
    ox0, ox1, ob, oh = 80, 700, 444, 40
    n6 = len(w6)
    play_ox = ox0 + (pos / length) * (ox1 - ox0)
    # overview: bottom-anchored stack (lows body, thin mids + highs on top),
    # as on the 3000's overall waveform
    lo6, mi6, hi6 = w6[:, 2], w6[:, 0] * 0.35, w6[:, 1] * 0.2
    tot = lo6 + mi6 + hi6
    nt = max(float(np.percentile(tot, 98)), 1.0)
    for x in range(ox0, ox1):
        i = min(int((x - ox0) / (ox1 - ox0) * n6), n6 - 1)
        y = ob
        if WAVE[0] != "3band":
            hh = min((lo6[i] + mi6[i] + hi6[i]) / nt, 1.0) * oh
            d.line((x, round(ob - hh), x, ob), fill=mono_col(w6[i], x < play_ox, i / max(n6, 1)))
            continue
        for v, colr in zip((lo6[i], mi6[i], hi6[i]), NOW):
            hh = v / nt * oh
            if x < play_ox:                         # played part lighter
                colr = tuple(min(255, int(q * 0.6 + 90)) for q in colr)
            y2 = max(ob - oh, y - hh)
            if y - y2 >= 0.5:
                d.line((x, round(y2), x, round(y)), fill=colr)
            y = y2
    d.line((ox0, ob + 2, play_ox, ob + 2), fill=RED, width=2)       # played
    d.line((play_ox, ob + 2, ox1, ob + 2), fill=WHITE, width=2)
    for m in range(int(length // 60) + 1):                          # ruler
        x = ox0 + m * 60 / length * (ox1 - ox0)
        d.line((x, ob + 5, x, ob + 10), fill=DIM)
        text(d, (x + 3, ob + 7), f"{m}:00", font(7), fill=DIM)
    for num, ms in sorted(cues.items()):
        x = ox0 + ms / 1000.0 / length * (ox1 - ox0)
        col = CUECOL[(num - 1) % 8]
        d.rectangle((x - 6, 388, x + 6, 400), fill=col)
        text(d, (x, 394), "ABCDEFGH"[num - 1], font(8, True), anchor="mm")
    d.line((play_ox, 400, play_ox, ob), fill=WHITE, width=2)
    d.polygon([(play_ox - 5, ob + 16), (play_ox + 5, ob + 16), (play_ox, ob + 9)],
              fill=ORANGE)
    box(d, (732, 393, 790, 411), outline=ORANGE)
    text(d, (761, 402), "MT", font(11, True), fill=ORANGE, anchor="mm")
    text(d, (760, 425), "KEY", font(8, True), fill=DIM, anchor="ma")
    text(d, (790, 463), key, font(26), anchor="rs")


# ---- CDJ-1500X view -----------------------------------------------------
GREYBTN = (58, 60, 64)
X15_BLUE = (30, 110, 235)
MTFILL = (140, 45, 25)


def sym(d, xy, ch, size, fill=WHITE, anchor="la"):
    """symbols (note, arrows) Avenir lacks: draw them with Helvetica Neue"""
    d.text(xy, ch, font=ImageFont.truetype(HN, size, index=0), fill=fill,
           anchor=anchor)


def rbox(d, r, fill=None, outline=None, w=1, rad=5):
    d.rounded_rectangle(r, radius=rad, fill=fill, outline=outline, width=w)


X15_GAIN = (0.22, 0.28, 0.75)          # low (edge), mid, high (core)


def wave_strip(d, w, pos, play_x, cy, half, ppx, x0=0, x1=W, past=False):
    """1500X look: bands stacked outward from the centre line -- highs as the
    white core, mids orange around it, lows a blue edge outside; entries per
    px = ppx. `past` = left of the playhead in played colours."""
    cur = pos * 150.0
    n = len(w)
    for x in range(x0, x1):
        i = int(cur + (x - play_x) * ppx)
        if not 0 <= i < n:
            continue
        if WAVE[0] != "3band":
            hh = int(min(mono_h(w[i]), 1.0) * half)
            if hh > 0:
                d.line((x, cy - hh, x, cy + hh), fill=mono_col(w[i], past and x < play_x, i / max(n, 1)))
            continue
        mid, high, low = w[i]
        # peaky curve: transients tall, the steady bed small (1500X look)
        hi = min(high / NORM[2], 1.2) ** 2.2 * X15_GAIN[2]
        mi = hi + min(mid / NORM[1], 1.2) ** 1.8 * X15_GAIN[1]
        lo = mi + min(low / NORM[0], 1.2) ** 1.6 * X15_GAIN[0]
        cols = PAST if (past and x < play_x) else NOW
        for v, colr in ((lo, cols[0]), (mi, cols[1]), (hi, cols[2])):
            hh = int(min(v, 1.0) * half)
            if hh > 0:
                d.line((x, cy - hh, x, cy + hh), fill=colr)


def draw_1500x(d, img, w7, w6, beats, cues, title, artist, pos, bpm, key,
               ph=None, other=None, panel=None):
    """Layout measured on AlphaTheta's own 1500X screenshot (16:10 -> 800x480).
    700 view: the status-bar tabs are the 700's touch buttons."""
    n7 = len(w7)
    length = n7 / 150.0
    # ---- status bar y 0..50 ----------------------------------------------
    d.rectangle((0, 0, W, 50), fill=(22, 23, 26))
    d.rectangle((0, 0, 53, 50), fill=(18, 50, 110))
    d.rectangle((0, 0, 13, 13), fill=BG)          # player number tag
    text(d, (7, 7), "2", font(9, True), anchor="mm")
    text(d, (42, 8), "USB1", font(9, True), anchor="mm")
    d.rectangle((21, 15, 31, 30), outline=WHITE)
    d.rectangle((23, 11, 29, 15), outline=WHITE)
    text(d, (26, 39), "USB", font(10), anchor="mm")
    art = art_square(38)
    img.paste(art, (60, 6))
    t = title
    while d.textlength(t, font=tfont(19)) > 250 and len(t) > 4:
        t = t.rstrip("…")[:-1] + "…"
    note(d, 113, 16, 17, WHITE)
    text(d, (122, 5), t, tfont(19))
    text(d, (115, 31), f"{int(length // 60):02d}:{int(length % 60):02d}", tfont(13))
    text(d, (165, 31), "|", tfont(13), fill=DIM)
    text(d, (176, 31), f"{bpm:.1f}", tfont(13))
    text(d, (216, 31), "|", tfont(13), fill=DIM)
    text(d, (227, 31), key, tfont(13))
    tabs = ("BROWSE", "TAG\nLIST", "INFO", "MENU", "PERFORM")
    tw, gap, right = 60, 4, 700
    xf = right - len(tabs) * tw - (len(tabs) - 1) * gap
    for i, lab in enumerate(tabs):
        x0 = xf + i * (tw + gap)
        rbox(d, (x0, 6, x0 + tw, 44), fill=GREYBTN, rad=4)
        lines(d, (x0 + tw // 2, 25), lab, font(10, True))
    clock(d)
    for k in range(3):                               # menu (hamburger)
        d.line((774, 17 + k * 7, 792, 17 + k * 7), fill=WHITE, width=2)

    # ---- BACK + other deck strip y 58..100 -------------------------------
    rbox(d, (5, 62, 53, 98), fill=GREYBTN, rad=14)
    # back arrow: U-turn drawn as lines
    d.arc((22, 68, 38, 82), 270, 90, fill=WHITE, width=2)
    d.line((22, 82, 30, 82), fill=WHITE, width=2)
    d.line((22, 68, 30, 68), fill=WHITE, width=2)
    d.polygon([(19, 68), (24, 64), (24, 72)], fill=WHITE)
    text(d, (29, 90), "BACK", font(9, True), anchor="mm")
    d.ellipse((44, 63, 50, 69), fill=RED)
    d.rectangle((87, 62, 98, 74), fill=ORANGE)
    text(d, (92, 68), "1", font(9, True), fill=BG, anchor="mm")
    beat_ms = [b[2] for b in beats]
    ahead = [ms for ms in sorted(cues.values()) if ms / 1000.0 > pos]
    nb = sum(1 for ms in beat_ms if ahead and pos * 1000 < ms <= ahead[0])
    own = f"{nb // 4:02d}.{nb % 4 + 1}" if ahead else "--.-"
    text(d, (106, 69), "26.3" if other is not None else "--.-", font(16),
         fill=ORANGE, anchor="lm")
    text(d, (146, 72), "Bars", font(8), fill=ORANGE, anchor="lm")
    text(d, (106, 89), own, font(16), fill=(80, 160, 240), anchor="lm")
    text(d, (146, 92), "Bars", font(8), fill=(80, 160, 240), anchor="lm")
    play_x = 400                                     # CENTER position
    if other is not None:
        ow, opos = other
        wave_strip(d, ow, opos, play_x, 80, 18, 1.5, x0=180, past=True)
    d.line((play_x, 58, play_x, 102), fill=WHITE)

    # ---- main waveform: centre y 212, half 48 ------------------------------
    ppx = 1.2
    cur = pos * 150.0
    G = (dict(cy=186, half=36, t1=116, t2=228, num=229, cue=110, ph0=108, ph1=229, zoom=262)
         if panel else
         dict(cy=212, half=48, t1=120, t2=298, num=306, cue=114, ph0=112, ph1=306, zoom=322))
    wave_strip(d, w7, pos, play_x, G['cy'], G['half'], ppx)
    bars = 0
    for bn, bpmv, ms in beats:
        x = play_x + (ms / 1000.0 * 150 - cur) / ppx
        if 0 <= x < W:
            c = RED if bn == 1 else (120, 120, 124)
            d.line((x, G['t1'], x, G['t1'] + 7), fill=c)
            d.line((x, G['t2'], x, G['t2'] + 7), fill=c)
        if ms / 1000.0 > pos and bn == 1:
            bars += 1
            if bars in (1, 2) and 0 <= x < W:
                text(d, (x, G['num']), str(bars * 4), font(10, True), anchor="ma")
    for num, ms in sorted(cues.items()):
        x = play_x + (ms / 1000.0 * 150 - cur) / ppx
        if 0 <= x < W:
            d.rectangle((x - 6, G['cue'], x + 6, G['cue'] + 12), fill=CUECOL[(num - 1) % 8])
            text(d, (x, G['cue'] + 6), "ABCDEFGH"[num - 1], font(9, True), anchor="mm")
    d.line((play_x, G['ph0'], play_x, G['ph1']), fill=WHITE, width=2)
    d.polygon([(play_x - 4, G['ph1'] + 4), (play_x + 4, G['ph1'] + 4), (play_x, G['ph1'] - 3)], fill=ORANGE)
    z = G['zoom']
    d.rectangle((724, z, 758, z + 11), outline=X15_BLUE)
    text(d, (741, z + 6), "ZOOM", font(9, True), fill=X15_BLUE, anchor="mm")
    text(d, (765, z + 6), "GRID", font(9, True), fill=DIM, anchor="lm")
    if panel:
        panel(d, 276, 343)

    # ---- info row y 348..396 ---------------------------------------------
    rbox(d, (5, 349, 52, 394), outline=EDGE, rad=3)
    text(d, (28, 353), "PLAYER", font(9, True), fill=DIM, anchor="ma")
    text(d, (28, 380), "2", font(24), anchor="mm")
    d.line((78, 353, 78, 359), fill=DIM)                # small down arrow
    d.polygon([(75, 357), (81, 357), (78, 361)], fill=DIM)
    text(d, (95, 352), "TRACK", font(9, True), fill=DIM, anchor="ma")
    text(d, (92, 376), "02", font(20), anchor="mm")
    rbox(d, (123, 363, 174, 380), fill=X15_BLUE, rad=3)
    text(d, (148, 371), "GATE CUE", font(9, True), anchor="mm")
    text(d, (209, 366), "SMART CUE", font(8, True), fill=DIM, anchor="mm")
    text(d, (209, 377), "AUTO CUE", font(8, True), fill=DIM, anchor="mm")
    rem = max(length - pos, 0)
    text(d, (250, 350), "REMAIN", font(9, True), fill=DIM)
    text(d, (288, 350), "/ TIME", font(9, True), fill=(90, 90, 94))
    text(d, (366, 350), "SINGLE", font(9, True), fill=DIM)
    big = f"{int(rem // 60):02d}:{int(rem % 60):02d}"
    fb = font(42, light=True)
    text(d, (248, 396), big, fb, anchor="ls")
    bw = text_width(d, big, fb)
    text(d, (250 + bw, 396), f".{int(rem % 1 * 1000):03d}", font(20, light=True),
         anchor="ls")
    rbox(d, (411, 349, 603, 394), outline=EDGE, rad=4)
    text(d, (420, 353), "TEMPO", font(9, True), fill=DIM)
    text(d, (482, 389), "+0.00", font(20, light=True), anchor="rs")
    text(d, (483, 389), "%", font(9), anchor="ls")
    rbox(d, (493, 358, 543, 386), outline=WHITE, rad=4)
    text(d, (518, 372), "±10", font(13, True), anchor="mm")
    rbox(d, (548, 358, 598, 386), fill=MTFILL, outline=(230, 90, 50), rad=4)
    text(d, (573, 372), "MT", font(12, True), anchor="mm")
    rbox(d, (610, 349, 796, 394), outline=EDGE, rad=4)
    text(d, (618, 353), "BPM", font(9, True), fill=DIM)
    bs = f"{bpm:.1f}"
    text(d, (664, 386), bs[:-2], font(30, light=True), anchor="rs")      # centred in the box
    text(d, (665, 386), bs[-2:], font(16, light=True), anchor="ls")
    # buttons a little shorter than the 1500X's so the INST.D. caption under
    # SYNC stays readable at 800x480 (on the 1500X it is 2.7x the pixels)
    rbox(d, (684, 354, 734, 381), fill=GREYBTN, rad=4)
    text(d, (709, 368), "SYNC", font(10, True), anchor="mm")
    d.line((690, 388, 696, 388), fill=DIM)
    text(d, (699, 388), "INST.D.", font(7), fill=DIM, anchor="lm")
    rbox(d, (740, 354, 792, 381), fill=GREYBTN, rad=4)
    text(d, (766, 368), "MASTER", font(10, True), anchor="mm")

    # ---- bottom row y 400..480 -----------------------------------------------
    rbox(d, (3, 402, 53, 420), outline=ORANGE, rad=3)
    text(d, (28, 411), "Q  1/2", font(10, True), fill=ORANGE, anchor="mm")
    text(d, (28, 428), "BEAT LOOP", font(8, True), fill=DIM, anchor="ma")
    text(d, (28, 446), "16", font(16), anchor="mm")
    rbox(d, (3, 458, 53, 477), fill=GREYBTN, rad=3)
    text(d, (28, 467), "SLIP", font(9, True), anchor="mm")
    ox0, ox1, ob, oh = 78, 790, 451, 24          # full width: no VINYL column
    span = ox1 - ox0
    n6 = len(w6)
    lo6, mi6, hi6 = w6[:, 2], w6[:, 0] * 0.35, w6[:, 1] * 0.2
    nt = max(float(np.percentile(lo6 + mi6 + hi6, 98)), 1.0)
    play_ox = ox0 + pos / length * span
    for x in range(ox0, ox1):
        i = min(int((x - ox0) / span * n6), n6 - 1)
        y = ob
        if WAVE[0] != "3band":
            hh = min((lo6[i] + mi6[i] + hi6[i]) / nt, 1.0) * oh
            d.line((x, round(ob - hh), x, ob), fill=mono_col(w6[i], x < play_ox, i / max(n6, 1)))
            continue
        for v, colr in zip((lo6[i], mi6[i], hi6[i]), NOW):
            y2 = max(ob - oh, y - v / nt * oh)
            if y - y2 >= 0.5:
                d.line((x, round(y2), x, round(y)), fill=colr)
            y = y2
    d.line((ox0, ob + 2, ox1, ob + 2), fill=WHITE)
    if ph:                                             # phrase strip
        mood, endb, ents = ph
        nbeats = max(len(beats), 1)

        def bx(beat):
            k = min(max(beat - 1, 0), nbeats - 1)
            return ox0 + beats[k][2] / 1000.0 / length * span
        for k, (b0, lab) in enumerate(ents):
            b1 = ents[k + 1][0] if k + 1 < len(ents) else endb
            xa, xb = bx(b0), bx(b1)
            col = phrase_col(lab)
            d.rectangle((xa, 455, xb - 1, 464), fill=col)
            if xb - xa > 18:
                s_ = lab
                while d.textlength(s_, font=font(8, True)) > xb - xa - 4 and len(s_) > 2:
                    s_ = s_[:-2] + "."
                text(d, (xa + 2, 460), s_, font(8, True), fill=BG, anchor="lm")
    for num, ms in sorted(cues.items()):
        x = ox0 + ms / 1000.0 / length * span
        d.rectangle((x - 6, 408, x + 6, 420), fill=CUECOL[(num - 1) % 8])
        text(d, (x, 414), "ABCDEFGH"[num - 1], font(9, True), anchor="mm")
    d.line((play_ox, 408, play_ox, 464), fill=WHITE, width=2)
    d.polygon([(play_ox - 4, 470), (play_ox + 4, 470), (play_ox, 464)], fill=WHITE)
    # (the 1500X's VINYL SPEED / ADJUST TIME / VINYL column is left out:
    # too small to read at 800x480 -- user 2026-12-08)


# XDJ_MOCK_DECK=1: draw like the deck's 7-inch 800x480 panel can show it --
# no text under 9 px, text smoothing cut to 4 levels (the deck's 2-bit font
# blend), every colour cut to the deck's 16-bit RGB565.
DECK = os.environ.get("XDJ_MOCK_DECK") == "1"
MIN_PX = 9


def rgb565(img):
    a = np.asarray(img.convert("RGB"), np.uint32)
    r, g, b = a[..., 0] >> 3, a[..., 1] >> 2, a[..., 2] >> 3
    out = np.stack([r * 255 // 31, g * 255 // 63, b * 255 // 31], -1).astype(np.uint8)
    return Image.fromarray(out)


def theme(img, name):
    if DECK:
        img = rgb565(img)
    if name in (None, "", "stock"):
        return img
    from mods import themes as T
    spec = T.THEMES[name]
    a = np.asarray(img, np.uint32)
    c = ((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)
    m = T.map_colours(c.astype(np.uint16), spec).astype(np.uint32)
    out = np.stack([((m >> 11) & 31) * 255 // 31, ((m >> 5) & 63) * 255 // 63,
                    (m & 31) * 255 // 31], -1).astype(np.uint8)
    return Image.fromarray(out)


def set_track(w7, w6):
    """per-track band gain (the 99th/97th percentile of each band)"""
    for k, col in enumerate((2, 0, 1)):          # low, mid, high columns
        NORM[k] = max(float(np.percentile(w7[:, col], 99)), 1.0)
        NORM6[k] = max(float(np.percentile(w6[:, col], 97)), 1.0)


def render(view, w7, w6, beats, cues, title, artist, pos, bpm, key,
           theme_name="stock", ph=None, other=None, panel=None, wave="3band"):
    """the whole view picture (same code the standalone mock-up prints)"""
    FONTSET[0] = view
    WAVE[0] = wave or "3band"
    try:
        return _render(view, w7, w6, beats, cues, title, artist, pos, bpm, key,
                       theme_name, ph, other, panel)
    finally:
        WAVE[0] = "3band"


def _render(view, w7, w6, beats, cues, title, artist, pos, bpm, key,
            theme_name, ph, other, panel):
    img = Image.new("RGB", (W, H), BG)
    if view == "1500x":
        draw_1500x(ImageDraw.Draw(img), img, w7, w6, beats, cues, title,
                   artist, pos, bpm, key, ph=ph, other=other, panel=panel)
    else:
        draw(ImageDraw.Draw(img), img, w7, w6, beats, cues, title, artist,
             pos, bpm, key, panel=panel)
    return theme(img, theme_name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir", nargs="?", default=DEF_DIR)
    ap.add_argument("--pos", type=float, default=-1.0,
                    help="seconds; default = the busiest part of the track")
    ap.add_argument("--theme", default="stock")
    ap.add_argument("--view", default="3000", choices=("3000", "1500x"))
    ap.add_argument("--other", default=os.path.join(
        STICK, "PIONEER/USBANLZ/P013/0002830D"),
        help="1500x: ANLZ dir of the other deck's track (top strip)")
    ap.add_argument("--key", default="Am")
    ap.add_argument("--out", default=os.path.join(ROOT, "screenshots/view_mockup"))
    a = ap.parse_args()
    w7, w6, beats, cues, path = load(a.dir)
    base = os.path.splitext(os.path.basename(path or "track"))[0]
    artist, _, title = base.partition(" - ")
    title = title or base
    if "(Avi" in title and not title.endswith(")"):
        title = title.replace("(Avi", "(Avicii Edit)")
    bpm = beats[0][1] / 100.0 if beats else 0.0
    set_track(w7, w6)
    if a.pos < 0:                                # loudest 8 s of lows
        lo = np.convolve(w7[:, 2], np.ones(1200) / 1200, "valid")
        a.pos = float(np.argmax(lo)) / 150.0 + 1.0
    other = None
    if a.view == "1500x" and a.other and os.path.isdir(a.other):
        ow = load(a.other)[0]
        other = (ow, len(ow) / 150.0 * 0.4)
    img = render(a.view, w7, w6, beats, cues, title, artist, a.pos, bpm,
                 a.key, a.theme, ph=phrases(a.dir), other=other)
    os.makedirs(a.out, exist_ok=True)
    p = os.path.join(a.out, f"{a.view}_{a.theme}.png")
    img.save(p)
    img.resize((W * 2, H * 2), Image.LANCZOS).save(p.replace(".png", "_2x.png"))
    print(p)


if __name__ == "__main__":
    main()
