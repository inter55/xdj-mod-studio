#!/usr/bin/env python3
"""screen_spec.py -- "design your own screen": one small JSON description
(a SCREEN SPEC) -> the 800x480 main screen.

A spec is data only (no pictures, no code), so it can be shared safely and
the deck's view engine can draw the same thing later from the same fields:

  {"name": "studio", "font": "outfit", "radius": 10, "caps": true,
   "colors": {"bg": "#0b0c10", "panel": "#15171d", "text": "#eef0f5",
              "dim": "#8b90a0", "accent": "#19d3c5", "warn": "#ff5a5f",
              "low": "#7b4dff", "mid": "#19d3c5", "high": "#f5f6fa"},
   "blocks": [                       # top to bottom, full width
     {"type": "header", "h": 50, "cover": true, "nav": true},
     {"type": "beatbar", "h": 22},
     {"type": "waveform", "playhead": 0.33, "zoom": 2, "style": "bands",
      "played": 0.42},              # takes the height that is left
     {"type": "tiles", "h": 92, "items": ["time", "tempo", "key", "bpm"]},
     {"type": "overview", "h": 54},
     {"type": "buttons", "h": 36}]}

Fixed building blocks, fixed list of free (SIL OFL) fonts in tools/fonts:
people choose, order, size and colour them; they cannot add new kinds.
clean() checks a spec and returns a safe copy (raises SpecError).

    .venv/bin/python tools/screen_spec.py [spec.json] [--out PNG]
"""
import json
import os
import re
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import view_mockup as V          # noqa: E402

W, H = 800, 480
FONT_DIR = os.path.join(HERE, "fonts")
# id -> (file, lightest weight it has, label shown in the app)
FONTS = {
    "outfit": ("Outfit-VF.ttf", 100, "Outfit"),
    "spartan": ("LeagueSpartan-VF.ttf", 100, "League Spartan"),
    "lexend": ("Lexend-VF.ttf", 100, "Lexend"),
    "figtree": ("Figtree-VF.ttf", 300, "Figtree"),
    "jost": ("Jost-VF.ttf", 100, "Jost"),
    "montserrat": ("Montserrat-VF.ttf", 100, "Montserrat"),
    "redhat": ("RedHatDisplay-VF.ttf", 300, "Red Hat Display"),
    "urbanist": ("Urbanist-VF.ttf", 100, "Urbanist"),
}
# your own fonts (Studio > Look > Font > Add your own): .ttf / .otf copied
# here as user-<name>.ttf. They are turned into small letter pictures on the
# Mac; the deck never reads the font file. A design that uses one cannot be
# shared in Community (we would be handing out someone's font).
USER_FONT_DIR = os.environ.get("XDJ_USER_FONTS") or os.path.expanduser(
    "~/Library/Application Support/XDJ Mod Studio/fonts")
USER_RE = re.compile(r"^user-[a-z0-9][a-z0-9-]{0,30}$")


def user_fonts():
    """{id: (path, label)} of the fonts the user added"""
    out = {}
    try:
        for f in sorted(os.listdir(USER_FONT_DIR)):
            n, ext = os.path.splitext(f)
            if ext.lower() in (".ttf", ".otf") and USER_RE.match(n):
                out[n] = (os.path.join(USER_FONT_DIR, f), n[5:].replace("-", " ").title())
    except OSError:
        pass
    return out


def font_path(fid):
    if fid in FONTS:
        return os.path.join(FONT_DIR, FONTS[fid][0]), FONTS[fid][1]
    u = user_fonts().get(fid)
    if u:
        return u[0], 100
    raise SpecError("font not found: " + fid)


def add_user_font(src):
    """copy a font file in; returns its id. Raises SpecError if it is not a
    font Pillow can draw the letters with"""
    name = re.sub(r"[^a-z0-9]+", "-", os.path.splitext(os.path.basename(src))[0].lower()).strip("-")[:30]
    if not name:
        raise SpecError("that file name has no letters")
    ext = os.path.splitext(src)[1].lower()
    if ext not in (".ttf", ".otf"):
        raise SpecError("pick a .ttf or .otf font file")
    if os.path.getsize(src) > 20 * 1024 * 1024:
        raise SpecError("that font file is too big")
    try:
        f = ImageFont.truetype(src, 24)
        if f.getbbox("Ag8") is None:
            raise OSError
    except OSError:
        raise SpecError("that file is not a font the app can use")
    os.makedirs(USER_FONT_DIR, exist_ok=True)
    fid = "user-" + name
    import shutil
    shutil.copyfile(src, os.path.join(USER_FONT_DIR, fid + ext))
    return fid


COLOR_KEYS = ("bg", "panel", "text", "dim", "accent", "warn", "low", "mid", "high")
TILE_ITEMS = ("track", "time", "tempo", "key", "bpm")
# type -> (min h, max h, default h); waveform has no h (gets what is left)
BLOCKS = {
    "header": (36, 70, 50),
    "beatbar": (14, 32, 22),
    "waveform": (120, 400, None),
    "tiles": (56, 130, 92),
    "overview": (28, 80, 54),
    "buttons": (26, 84, 64),
}
REQUIRED = ("header", "waveform")

DEFAULT = {
    "name": "studio", "font": "outfit", "radius": 10, "caps": True,
    "colors": {"bg": "#0b0c10", "panel": "#15171d", "text": "#eef0f5",
               "dim": "#8b90a0", "accent": "#19d3c5", "warn": "#ff5a5f",
               "low": "#7b4dff", "mid": "#19d3c5", "high": "#f5f6fa"},
    "blocks": [
        {"type": "header", "h": 50, "cover": True, "nav": True},
        {"type": "beatbar", "h": 22},
        {"type": "waveform", "playhead": 0.33, "zoom": 2, "style": "bands", "played": 0.42},
        {"type": "tiles", "h": 92, "items": ["track", "time", "tempo", "key", "bpm"]},
        {"type": "overview", "h": 54},
        {"type": "buttons", "h": 64},
    ],
}

# a few ready-made starting points for the editor
PRESETS = {
    "studio": DEFAULT,
    "big-wave": {
        "name": "big-wave", "font": "spartan", "radius": 4, "caps": True,
        "colors": {"bg": "#000000", "panel": "#101010", "text": "#ffffff",
                   "dim": "#9a9a9a", "accent": "#ff8a00", "warn": "#ff3b30",
                   "low": "#ff8a00", "mid": "#ffd36a", "high": "#ffffff"},
        "blocks": [
            {"type": "header", "h": 44, "cover": True, "nav": True},
            {"type": "waveform", "playhead": 0.5, "zoom": 2, "style": "bands", "played": 0.35},
            {"type": "tiles", "h": 72, "items": ["track", "time", "tempo", "bpm", "key"]},
            {"type": "overview", "h": 40},
            {"type": "buttons", "h": 56},
        ],
    },
    "minimal": {
        "name": "minimal", "font": "jost", "radius": 0, "caps": False,
        "colors": {"bg": "#101418", "panel": "#101418", "text": "#e8eef3",
                   "dim": "#6f7d88", "accent": "#7cd4ff", "warn": "#ff6b6b",
                   "low": "#3a5468", "mid": "#7cd4ff", "high": "#e8eef3"},
        "blocks": [
            {"type": "header", "h": 46, "cover": False, "nav": True},
            {"type": "waveform", "playhead": 0.4, "zoom": 3, "style": "mono", "played": 0.3},
            {"type": "overview", "h": 36},
            {"type": "tiles", "h": 70, "items": ["track", "time", "tempo", "bpm"]},
            {"type": "buttons", "h": 56},
        ],
    },
}


class SpecError(ValueError):
    pass


_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _num(v, lo, hi, field, integer=False):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise SpecError(f"{field} must be a number")
    if not lo <= v <= hi:
        raise SpecError(f"{field} must be {lo}..{hi}")
    return int(round(v)) if integer else float(v)


def clean(spec):
    """checked, normalised copy of a spec; raises SpecError"""
    if not isinstance(spec, dict):
        raise SpecError("screen must be an object")
    extra = set(spec) - {"name", "font", "radius", "caps", "colors", "blocks", "items"}
    if extra:
        raise SpecError("unknown fields: " + ", ".join(sorted(extra)))
    name = spec.get("name", "my-screen")
    if not isinstance(name, str) or not re.match(r"^[a-z0-9][a-z0-9-]{0,31}$", name):
        raise SpecError("name: 1-32 of a-z 0-9 -")
    font = spec.get("font", "outfit")
    if font not in FONTS and not (isinstance(font, str) and USER_RE.match(font) and font in user_fonts()):
        raise SpecError("font must be one of " + ", ".join(FONTS) + " or one you added")
    cols = spec.get("colors", {})
    if not isinstance(cols, dict) or set(cols) - set(COLOR_KEYS):
        raise SpecError("colors: only " + ", ".join(COLOR_KEYS))
    outc = dict(DEFAULT["colors"])
    for k, v in cols.items():
        if not isinstance(v, str) or not _HEX.match(v):
            raise SpecError(f"colors.{k} must be #rrggbb")
        outc[k] = v.lower()
    if "items" in spec:
        if "blocks" in spec:
            raise SpecError("a screen has blocks OR items, not both")
        return {"name": name, "font": font,
                "radius": _num(spec.get("radius", 10), 0, 16, "radius", True),
                "caps": bool(spec.get("caps", True)), "colors": outc,
                "items": clean_items(spec["items"])}
    blocks = spec.get("blocks")
    if not isinstance(blocks, list) or not 2 <= len(blocks) <= len(BLOCKS):
        raise SpecError(f"blocks: 2..{len(BLOCKS)} entries")
    out, seen, fixed = [], set(), 0
    for i, b in enumerate(blocks):
        f = f"blocks[{i}]"
        if not isinstance(b, dict) or b.get("type") not in BLOCKS:
            raise SpecError(f"{f}.type must be one of " + ", ".join(BLOCKS))
        t = b["type"]
        if t in seen:
            raise SpecError(f"{f}: {t} used twice")
        seen.add(t)
        lo, hi, dflt = BLOCKS[t]
        allowed = {"type", "h"} | {
            "header": {"cover", "nav"}, "waveform": {"playhead", "zoom", "style", "played"},
            "tiles": {"items"}}.get(t, set())
        if set(b) - allowed:
            raise SpecError(f"{f}: unknown fields " + ", ".join(sorted(set(b) - allowed)))
        o = {"type": t}
        if t == "waveform":
            o["playhead"] = _num(b.get("playhead", 0.33), 0.15, 0.85, f + ".playhead")
            o["zoom"] = _num(b.get("zoom", 2), 1, 4, f + ".zoom", True)
            o["played"] = _num(b.get("played", 0.42), 0.15, 1.0, f + ".played")
            o["style"] = b.get("style", "bands")
            if o["style"] not in ("bands", "mono", "stack"):
                raise SpecError(f + ".style must be bands, mono or stack")
        else:
            o["h"] = _num(b.get("h", dflt), lo, hi, f + ".h", True)
            fixed += o["h"]
        if t == "header":
            for k in ("cover", "nav"):
                o[k] = bool(b.get(k, True))
        if t == "tiles":
            it = b.get("items", list(TILE_ITEMS))
            if (not isinstance(it, list) or not 1 <= len(it) <= 5
                    or any(x not in TILE_ITEMS for x in it) or len(set(it)) != len(it)):
                raise SpecError(f + ".items: 1-5 of " + ", ".join(TILE_ITEMS))
            o["items"] = list(it)
        out.append(o)
    for r in REQUIRED:
        if r not in seen:
            raise SpecError(f"a screen needs a {r}")
    if H - fixed < BLOCKS["waveform"][0]:
        raise SpecError(f"too tall: the waveform needs at least {BLOCKS['waveform'][0]} px")
    return {"name": name, "font": font,
            "radius": _num(spec.get("radius", 10), 0, 16, "radius", True),
            "caps": bool(spec.get("caps", True)), "colors": outc, "blocks": out}


# ---------------------------------------------------------------- drawing --
def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _weight(f, w):
    """variable fonts: set the weight; a fixed-weight font stays as it is"""
    try:
        axes = f.get_variation_axes()
        if axes:
            a = axes[0]
            f.set_variation_by_axes([min(max(w, a["minimum"]), a["maximum"])] +
                                    [x["default"] for x in axes[1:]])
    except (OSError, AttributeError, KeyError):
        pass


def patch(img, draw):
    """run draw() (something of the BPM / the beat rulers in the still picture)
    -> the record that lets the deck paint it over: UTILITY > VINYL MIXING MODE"""
    from PIL import ImageChops
    was = img.copy()
    draw()
    # a box in the background's own colour draws nothing: one pixel of what is there
    box = ImageChops.difference(was, img).getbbox() or (0, 0, 1, 1)
    return {"kind": "patch", "box": box, "c": was.getpixel(box[:2])}


class Painter:
    def __init__(self, spec, img):
        self.s = spec
        self.img = img
        self.d = ImageDraw.Draw(img)
        self.c = {k: _rgb(v) for k, v in spec["colors"].items()}
        self.c["panel2"] = _mix(self.c["panel"], self.c["text"], 0.08)
        self.c["line"] = _mix(self.c["panel"], self.c["text"], 0.14)
        self.path, self.wmin = font_path(spec["font"])
        # compile mode (the deck): a list -> live values are RECORDED as
        # fields instead of drawn, so the background picture has holes
        self.rec = None
        self.r = spec["radius"]
        self._f = {}

    def F(self, size, weight=400):
        if V.DECK:
            size = max(size, V.MIN_PX)
        weight = max(weight, self.wmin)
        k = (size, weight)
        if k not in self._f:
            f = ImageFont.truetype(self.path, size)
            _weight(f, weight)
            f._w = weight
            f._mk = lambda sz, w=weight, p=self.path: self._big(p, sz, w)
            self._f[k] = f
        return self._f[k]

    @staticmethod
    def _big(p, size, w):
        f = ImageFont.truetype(p, size)
        _weight(f, w)
        return f

    def T(self, xy, s, f, fill=None, anchor="la", track=0):
        fill = fill or self.c["text"]
        d = self.d
        if not track:
            V.text(d, xy, s, f, fill=fill, anchor=anchor)
            return
        w = sum(d.textlength(c, font=f) for c in s) + track * (len(s) - 1)
        x = xy[0] - (w / 2 if anchor[0] == "m" else w if anchor[0] == "r" else 0)
        for c in s:
            V.text(d, (x, xy[1]), c, f, fill=fill, anchor="l" + anchor[1])
            x += d.textlength(c, font=f) + track

    def label(self, xy, s, fill=None, anchor="la"):
        if s == "bpm" and self.rec is not None:
            self.rec.append(patch(self.img, lambda: self._label(xy, s, fill, anchor)))
        else:
            self._label(xy, s, fill, anchor)

    def _label(self, xy, s, fill, anchor):
        caps = self.s["caps"]
        self.T(xy, s.upper() if caps else s.capitalize(), self.F(9 if caps else 10, 600),
               fill=fill or self.c["dim"], anchor=anchor, track=1.2 if caps else 0.3)

    def box(self, r, fill, outline=None):
        rad = min(self.r, (r[3] - r[1]) // 2)
        if rad:
            self.d.rounded_rectangle(r, radius=rad, fill=fill, outline=outline)
        else:
            self.d.rectangle(r, fill=fill, outline=outline)

    def live(self, r, xy, segs, anchor="ls", warn=False):
        """a value that changes while the deck plays. r = the piece's box
        (the deck clears that band before redrawing), xy = origin, segs =
        [(source, sample text, font, colour, warn colour or None)], drawn
        one after the other. anchor[0]: l left from x, r right to x, m
        centred on x, p first segment right of x .. rest left from x+2;
        anchor[1]: s baseline, m middle."""
        if self.rec is not None:
            self.rec.append({"kind": "text", "box": tuple(int(v) for v in r),
                             "xy": (float(xy[0]), float(xy[1])), "anchor": anchor,
                             "segs": [(src, f.size, f._w, col, wcol) for src, _t, f, col, wcol in segs]})
            return
        d = self.d
        ws = [d.textlength(tx, font=f) for _s, tx, f, _c, _w in segs]
        x, y = xy
        a, b = anchor[0], anchor[1]
        if a == "p":
            self.T((x, y), segs[0][1], segs[0][2], fill=(segs[0][4] if warn and segs[0][4] else segs[0][3]),
                   anchor="r" + b)
            x += 2
            segs = segs[1:]
            ws = ws[1:]
            a = "l"
        tot = sum(ws)
        x = x - tot if a == "r" else x - tot / 2 if a == "m" else x
        for (src, tx, f, col, wcol), w in zip(segs, ws):
            self.T((x, y), tx, f, fill=wcol if warn and wcol else col, anchor="l" + b)
            x += w

    def live_shape(self, kind, **kw):
        """progress bar / beat dots, recorded for the deck in compile mode"""
        if self.rec is not None:
            self.rec.append({"kind": kind, **kw})
            return True
        return False

    def lit_button(self, r, which, preview_lit=False):
        """a deck touch button: unlit in the background, the lit look is a
        picture the deck swaps in while the stock button would be lit"""
        r = tuple(int(v) for v in r)
        col = self.c[LIT_COL.get(which, "accent")]
        if self.rec is not None:
            sub = Image.new("RGB", (r[2] - r[0] + 1, r[3] - r[1] + 1), self.c["bg"])
            q = Painter(self.s, sub)
            q.c = self.c
            q._draw_btn((0, 0, r[2] - r[0], r[3] - r[1]), which, True, col)
            self.rec.append({"kind": "button", "which": which, "box": r, "lit": sub})
            if which in ("sync", "master"):
                self.rec.append(patch(self.img, lambda: self._draw_btn(r, which, False, col)))
            else:
                self._draw_btn(r, which, False, col)
            return
        self._draw_btn(r, which, preview_lit, col)

    def _draw_btn(self, r, which, on, col):
        if which in ("call <", "call >"):
            self.pill(r, "", on=on, col=col, frame_only=True)
            cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
            a = max(4, min(r[2] - r[0], r[3] - r[1]) // 5)
            pts = ([(cx + a * 0.6, cy - a), (cx + a * 0.6, cy + a), (cx - a * 0.8, cy)] if which == "call <"
                   else [(cx - a * 0.6, cy - a), (cx - a * 0.6, cy + a), (cx + a * 0.8, cy)])
            self.d.polygon(pts, fill=self.c["bg"] if on else self.c["text"])
            return
        self.pill(r, which, on=on, col=col)

    def pill(self, r, s, on=False, col=None, src=None, frame_only=False):
        col = col or self.c["accent"]
        rad = min(self.r * 2, (r[3] - r[1]) // 2)
        kw = dict(fill=col if on else self.c["panel2"], outline=None if on else self.c["line"])
        if rad:
            self.d.rounded_rectangle(r, radius=rad, **kw)
        else:
            self.d.rectangle(r, **kw)
        caps = self.s["caps"]
        fg = self.c["bg"] if on else self.c["text"]
        if frame_only:
            return
        if src:                                    # live chip text (Camelot)
            self.live(r, ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2 + 1), [(src, s, self.F(10, 600), fg, None)], "mm")
            return
        self.T(((r[0] + r[2]) / 2, (r[1] + r[3]) / 2 + 1), s.upper() if caps or len(s) <= 3 else s.title(),
               self.F(10, 600), fill=fg, anchor="mm", track=0.8 if caps else 0)


def _fit(p, s, f, w):
    while p.d.textlength(s, font=f) > w and len(s) > 4:
        s = s.rstrip("…")[:-1] + "…"
    return s


def b_header(p, y0, y1, b, t):
    c = p.c
    h = y1 - y0
    sq = h - 14
    x = 8
    p.box((x, y0 + 7, x + sq, y1 - 7), c["accent"])
    p.T((x + sq / 2, y0 + 7 + sq * 0.42), "2", p.F(int(sq * 0.5), 600), fill=c["bg"], anchor="mm")
    p.T((x + sq / 2, y1 - 7 - sq * 0.17), "USB", p.F(7, 700), fill=c["bg"], anchor="mm")
    x += sq + 8
    if b["cover"]:
        art = V.art_square(sq)
        m = Image.new("L", (sq, sq), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, sq - 1, sq - 1), radius=min(p.r, sq // 2), fill=255)
        p.img.paste(art, (x, y0 + 7), m)
        x += sq + 10
    right = 788
    if b["nav"]:
        nav = ("browse", "tag list", "info", "menu", "perform")
        ws = [80 if s == "tag list" else 66 for s in nav]
        nx = 788 - sum(ws) - 6 * (len(ws) - 1)
        for s, w in zip(nav, ws):
            p.pill((nx, y0 + 11, nx + w, y1 - 11), s)
            nx += w + 6
        right = 788 - sum(ws) - 30
    ts = max(14, int(h * 0.36))
    p.T((x, y0 + h * 0.12), _fit(p, t["title"], p.F(ts, 600), right - x), p.F(ts, 600))
    p.T((x, y0 + h * 0.58), _fit(p, t["artist"] or "—", p.F(12), right - x), p.F(12), fill=c["dim"])


def b_beatbar(p, y0, y1, b, t):
    c = p.c
    cy = (y0 + y1) / 2
    k = int(np.searchsorted(t["beat_ms"], t["pos"] * 1000.0, side="right")) - 1
    bar, beat = (k // 4 + 1, k % 4 + 1) if k >= 0 else (0, 0)
    p.label((12, cy), "bar", anchor="lm")
    p.T((40, cy), f"{bar}.{beat}", p.F(15, 500), anchor="lm")
    r = min(5, (y1 - y0) // 2 - 2)
    for i in range(4):
        cx = 104 + i * 16
        on = i < beat
        p.d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=c["accent"] if on else c["panel2"],
                    outline=None if on else c["line"])
    ahead = [ms for ms in sorted(t["cues"].values()) if ms / 1000.0 > t["pos"]]
    if ahead:
        nb = sum(1 for ms in t["beat_ms"] if t["pos"] * 1000 < ms <= ahead[0])
        p.label((788, cy), f"next cue in {nb // 4}.{nb % 4} bars", anchor="rm")


CUE_COLS = [(255, 90, 95), (25, 211, 197), (123, 220, 90), (155, 77, 255),
            (255, 179, 71), (80, 150, 255), (255, 120, 200), (230, 230, 230)]


def b_waveform(p, y0, y1, b, t):
    c, d = p.c, p.d
    w7 = t["w7"]
    n7 = len(w7)
    cy, half = (y0 + y1) // 2, (y1 - y0) // 2 - 6
    play_x = int(W * b["playhead"])
    ppx = (0.7, 1.4, 2.1, 2.8)[b["zoom"] - 1]
    cur = t["pos"] * 150.0
    xs = np.arange(W)
    idx = (cur + (xs - play_x) * ppx).astype(int)
    ok = (idx >= 0) & (idx < n7)
    e = np.zeros((W, 3))
    e[ok] = w7[idx[ok]]
    bands = (c["low"], c["mid"], c["high"])
    for x in range(W):
        if not ok[x]:
            continue
        played = x < play_x
        lay = V.layers(e[x])
        if b["style"] == "stack":          # 1500X: highs core, mids, lows outside
            lo, mi, hi = (min(v / g, 1.2) for v, g in zip(lay, V.GAIN))   # = view_mockup.wave_strip
            h3 = hi ** 2.2 * V.X15_GAIN[2]
            h2 = h3 + mi ** 1.8 * V.X15_GAIN[1]
            h1 = h2 + lo ** 1.6 * V.X15_GAIN[0]
            for v, col in ((h1, c["low"]), (h2, c["mid"]), (h3, c["high"])):
                hh = int(min(v, 1.0) * half)
                if hh > 0:
                    d.line((x, cy - hh, x, cy + hh),
                           fill=_mix(c["bg"], col, b["played"]) if played else col)
            continue
        if b["style"] == "mono":
            lay, cols = [max(lay)], [c["mid"]]
        else:
            cols = bands
        for v, col in zip(lay, cols):
            hh = int(v * half * 0.82)
            if hh > 0:
                d.line((x, cy - hh, x, cy + hh),
                       fill=_mix(c["bg"], col, b["played"]) if played else col)
    for bn, _bpm, ms in t["beats"]:
        x = play_x + (ms / 1000.0 * 150 - cur) / ppx
        if 0 <= x < W:
            L, col = (8, c["text"]) if bn == 1 else (4, c["dim"])
            d.line((x, y0, x, y0 + L), fill=col)
            d.line((x, y1 - L, x, y1), fill=col)
    for num, ms in sorted(t["cues"].items()):
        x = play_x + (ms / 1000.0 * 150 - cur) / ppx
        if 0 <= x < W:
            col = CUE_COLS[(num - 1) % 8]
            d.line((x, y0 + 12, x, y1), fill=col)
            d.rounded_rectangle((x, y0 + 10, x + 16, y0 + 26), radius=min(4, p.r), fill=col)
            p.T((x + 8, y0 + 18), "ABCDEFGH"[num - 1], p.F(10, 700), fill=c["bg"], anchor="mm")
    for r, a in ((4, 0.18), (2, 0.4)):
        d.rectangle((play_x - r, y0, play_x + r, y1), fill=_mix(c["bg"], c["accent"], a))
    d.rectangle((play_x - 1, y0 - 2, play_x + 1, y1 + 2), fill=c["high"])


def _camelot(key):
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


WEIGHT = {"track": 0.55, "time": 1.6, "tempo": 1.0, "key": 0.7, "bpm": 1.15}


def b_tiles(p, y0, y1, b, t):
    c = p.c
    items = b["items"]
    gap = 8
    total = 784 - gap * (len(items) - 1)
    ws = [WEIGHT[i] for i in items]
    x = 8
    h = y1 - y0
    big = max(20, int(h * 0.52))
    for it, wt in zip(items, ws):
        w = int(total * wt / sum(ws))
        r = (x, y0, x + w, y1)
        warn = it == "time" and t["rem"] < 30
        p.box(r, c["panel"])
        if it in ("time", "bpm"):
            bar = c["warn"] if warn else c["accent"]
            p.d.rectangle((x, y0 + min(p.r, 6), x + 2, y1 - min(p.r, 6)), fill=bar)
        lx, base = x + 12, y1 - max(10, int(h * 0.15))
        if it == "time":
            p.label((lx, y0 + 9), "remaining")
            rem = t["rem"]
            s = f"{int(rem // 60):02d}:{int(rem % 60):02d}"
            fb = p.F(big, 300)
            col = c["warn"] if warn else c["text"]
            p.T((lx - 2, base), s, fb, fill=col, anchor="ls")
            p.T((lx + V.text_width(p.d, s, fb), base), f".{int(rem % 1 * 10)}",
                p.F(big // 2, 300), fill=col if warn else c["dim"], anchor="ls")
            fr = t["frac"]
            p.d.rectangle((lx, y1 - 7, x + w - 12, y1 - 5), fill=c["panel2"])
            p.d.rectangle((lx, y1 - 7, lx + int((w - 24) * fr), y1 - 5),
                          fill=c["warn"] if warn else c["accent"])
        elif it == "tempo":
            p.label((lx, y0 + 9), "tempo")
            p.pill((x + w - 106, y0 + 6, x + w - 62, y0 + 24), "mt", on=True,
                   col=_mix(c["warn"], (255, 200, 80), 0.7))
            p.pill((x + w - 56, y0 + 6, x + w - 10, y0 + 24), "±10")
            fb = p.F(int(big * 0.72), 300)
            p.T((lx, base), "+0.00", fb, anchor="ls")
            p.T((lx + V.text_width(p.d, "+0.00", fb) + 3, base), "%", p.F(14), fill=c["dim"], anchor="ls")
        elif it == "key":
            p.label((lx, y0 + 9), "key")
            p.T((lx, base), t["key"] or "—", p.F(int(big * 0.72), 300), anchor="ls")
            cam = _camelot(t["key"])
            if cam and w > 90:
                p.pill((x + w - 46, y0 + 6, x + w - 8, y0 + 24), cam)
        elif it == "bpm":
            p.label((lx, y0 + 9), "bpm", fill=c["accent"])
            if w > 150:
                p.pill((x + w - 80, y0 + 6, x + w - 10, y0 + 24), "master", on=True)
            bs = f"{t['bpm']:.1f}"
            rx = x + w - 48
            p.T((rx, base), bs[:-2], p.F(big, 300), fill=c["accent"], anchor="rs")
            p.T((rx + 2, base), bs[-2:], p.F(big // 2, 300), fill=c["accent"], anchor="ls")
        x += w + gap


def b_overview(p, y0, y1, b, t):
    c, d = p.c, p.d
    p.box((8, y0 + 2, 792, y1 - 2), c["panel"])
    ox0, ox1 = 12, 788
    ob, oh = y1 - 8, y1 - y0 - 18
    span = ox1 - ox0
    w6 = t["w6"]
    n6 = len(w6)
    play_ox = ox0 + t["frac"] * span
    lo, mi, hi = w6[:, 2], w6[:, 0] * 0.45, w6[:, 1] * 0.25
    nt = max(float(np.percentile(lo + mi + hi, 98)), 1.0)
    for x in range(ox0, ox1):
        i = min(int((x - ox0) / span * n6), n6 - 1)
        y = ob
        for v, col in ((lo[i], c["low"]), (mi[i], c["mid"]), (hi[i], c["high"])):
            y2 = max(ob - oh, y - v / nt * oh)
            if y - y2 >= 0.5:
                d.line((x, round(y2), x, round(y)),
                       fill=_mix(c["panel"], col, 0.45) if x < play_ox else col)
            y = y2
    L = t["length"]
    for mnt in range(1, int(L // 60) + 1):
        x = ox0 + mnt * 60 / L * span
        d.line((x, ob + 2, x, ob + 5), fill=c["dim"])
    for num, ms in sorted(t["cues"].items()):
        x = ox0 + ms / 1000.0 / L * span
        d.rectangle((x - 1, y0 + 5, x + 1, ob), fill=CUE_COLS[(num - 1) % 8])
    d.rectangle((play_ox - 1, y0 + 4, play_ox + 1, y1 - 4), fill=c["high"])


BUTTON_ROWS = (("vinyl brake", "slip", "time", "sync", "master", "quantize"),
               ("memory", "call <", "call >", "rekordbox", "link", "usb"))


def button_rects(y0, y1):
    """[(name, rect)] of the stacked touch-button block: one row of six when
    short, both rows (every stock control) from 56 px"""
    rows = BUTTON_ROWS if y1 - y0 >= 56 else BUTTON_ROWS[:1]
    rh = (y1 - y0) // len(rows)
    out = []
    for k, row in enumerate(rows):
        w = (784 - 8 * (len(row) - 1)) // len(row)
        for j, s in enumerate(row):
            x = 8 + j * (w + 8)
            out.append((s, (x, y0 + k * rh + 3, x + w, y0 + (k + 1) * rh - 3)))
    return out


def b_buttons(p, y0, y1, b, t):
    for s, r in button_rects(y0, y1):
        p.lit_button(r, s)


DRAW = {"header": b_header, "beatbar": b_beatbar, "waveform": b_waveform,
        "tiles": b_tiles, "overview": b_overview, "buttons": b_buttons}


def layout(spec):
    """[(block, y0, y1)] -- fixed blocks keep their height, waveform the rest"""
    fixed = sum(b["h"] for b in spec["blocks"] if b["type"] != "waveform")
    wave_h = H - 9 - fixed                       # the deck's front covers the last lines
    y, out = 0, []
    for b in spec["blocks"]:
        h = wave_h if b["type"] == "waveform" else b["h"]
        out.append((b, y, y + h))
        y += h
    return out


def track(w7, w6, beats, cues, title, artist, pos, bpm, key, length=None):
    length = length or len(w7) / 150.0
    return {"w7": w7, "w6": w6, "beats": beats, "beat_ms": [x[2] for x in beats],
            "cues": cues, "title": title, "artist": artist, "pos": pos, "bpm": bpm,
            "key": key, "length": length, "rem": max(length - pos, 0.0),
            "frac": min(pos / length, 1.0) if length else 0.0}


def render(spec, t):
    spec = clean(spec)
    img = Image.new("RGB", (W, H), _rgb(spec["colors"]["bg"]))
    p = Painter(spec, img)
    if "blocks" in spec:
        spec = to_items(spec)
    if "items" in spec:
        for it in spec["items"]:
            WIDGETS[it["type"]][1](p, (it["x"], it["y"], it["x"] + it["w"], it["y"] + it["h"]), it, t)
    else:
        for b, y0, y1 in layout(spec):
            DRAW[b["type"]](p, y0, y1, b, t)
    if V.DECK:
        img = V.theme(img, "stock")       # deck colour depth
    return img


# ------------------------------------------------------- free layout (items) --
# "make it from scratch": a list of pieces, each placed anywhere on the
# 800x480 screen with x, y, w, h. Drawn in list order (later = on top).
#   {"type": "waveform", "x": 0, "y": 60, "w": 800, "h": 240, ...options}
MAX_ITEMS = 40
BUTTONS = ("vinyl brake", "slip", "quantize", "sync", "master",
           "browse", "tag list", "info", "menu", "perform",
           "time", "memory", "call <", "call >", "rekordbox", "link", "usb")
# every touch control on the stock main screen: name -> (touch zone, stock
# rect x y w h). A design must place them all (missing_controls); the deck
# keeps the stock one where a design leaves one out, so nothing vanishes.
CONTROLS = {
    "browse": (0, (98, 10, 134, 55)), "tag list": (1, (232, 10, 134, 55)),
    "info": (2, (366, 10, 134, 55)), "menu": (3, (500, 10, 134, 55)),
    "perform": (4, (642, 10, 134, 55)),
    "rekordbox": (5, (18, 76, 68, 81)), "link": (6, (18, 157, 68, 81)), "usb": (7, (18, 238, 68, 81)),
    "vinyl brake": (8, (18, 341, 68, 53)), "slip": (9, (18, 403, 68, 53)),
    "time": (10, (191, 341, 68, 53)), "sync": (11, (642, 341, 67, 53)),
    "master": (12, (715, 341, 67, 53)),
    "call <": (15, (642, 154, 70, 53)), "call >": (16, (712, 154, 70, 53)),
    "quantize": (20, (642, 232, 67, 53)), "memory": (17, (715, 232, 67, 53)),
    "needle": (13, (116, 403, 500, 77)),            # touching the overview = needle search
}
# things the stock screen SHOWS that a design should show too (no touch)
INDICATORS = {"player": (18, 10, 72, 55), "track": (110, 338, 72, 62), "range": (642, 403, 56, 21)}
NAV = ("browse", "tag list", "info", "menu", "perform")


def controls_of(spec):
    """{control name: (x0, y0, x1, y1)} -- where this design puts each one"""
    spec = to_items(spec)
    out = _placed(spec)
    for it in spec["items"]:
        if it["type"] == "burger":             # the rest is in its list; what only shows something may stay away
            r = (it["x"], it["y"], it["x"] + it["w"], it["y"] + it["h"])
            for k, a in menu_rows(spec, r)[0]:
                out[k] = a
            for k in INDICATORS:
                out.setdefault(k, r)
    return out


def _placed(spec):
    out = {}
    for it in spec["items"]:
        r = (it["x"], it["y"], it["x"] + it["w"], it["y"] + it["h"])
        if it["type"] == "button":
            out.setdefault(it["which"], r)
        elif it["type"] == "nav":
            for s, rr in zip(NAV, nav_rects(r)):
                out.setdefault(s, rr)
        elif it["type"] == "overview":
            out.setdefault("needle", r)
        elif it["type"] in INDICATORS:
            out.setdefault(it["type"], r)
        elif it["type"] == "tempo" and it["h"] >= 54 and it.get("label", True):
            out.setdefault("range", r)
    return out


def missing_controls(spec):
    have = controls_of(spec)
    return [k for k in list(CONTROLS) + list(INDICATORS) if k not in have]


def add_missing(spec):
    """the same design as free pieces, with every missing control added at
    its stock place (the user can move it from there)"""
    spec = to_items(spec)
    items = list(spec["items"])
    for k in missing_controls(spec):
        if k == "needle":
            if not any(i["type"] == "overview" for i in items):
                items.append({"type": "overview", "x": 116, "y": 403, "w": 500, "h": 50})
        elif k == "range":
            if not any(i["type"] == "tempo" for i in items):
                items.append({"type": "tempo", "x": 590, "y": 300, "w": 200, "h": 84})
        elif k in INDICATORS:
            x, y, w, h = INDICATORS[k]
            items.append({"type": k, "x": x, "y": y, "w": w, "h": h})
        else:
            x, y, w, h = CONTROLS[k][1]
            items.append({"type": "button", "x": x, "y": y, "w": w, "h": h, "which": k})
    out = dict(spec)
    out["items"] = clean_items(items[:MAX_ITEMS])
    return out
ROLES = ("panel", "accent", "text", "dim", "warn", "low", "mid", "high")
ONCE = ("waveform", "overview", "burger")         # the deck has one of each


def _w_panel(p, r, it, t):
    p.box(r, p.c[it["color"]])


def _w_line(p, r, it, t):
    p.d.rectangle(r, fill=p.c[it["color"]])


def _fitsize(p, s, r, weight, frac=0.75, start=None):
    sz = start or max(9, int((r[3] - r[1]) * frac))
    while sz > 9 and p.d.textlength(s, font=p.F(sz, weight)) > r[2] - r[0]:
        sz -= 1
    return p.F(sz, weight)


def _w_text(p, r, it, t):
    s = it["text"]
    if p.s["caps"] and it.get("caps", False):
        s = s.upper()
    f = _fitsize(p, s, r, it["weight"])
    ax = {"left": (r[0], "l"), "center": ((r[0] + r[2]) / 2, "m"), "right": (r[2], "r")}[it["align"]]
    p.T((ax[0], (r[1] + r[3]) / 2), s, f, fill=p.c[it["color"]], anchor=ax[1] + "m")


def _w_title(p, r, it, t):
    f = p.F(max(10, int((r[3] - r[1]) * 0.78)), 600)
    p.live(r, (r[0], (r[1] + r[3]) / 2), [("title", _fit(p, t["title"], f, r[2] - r[0]), f,
                                            p.c[it["color"]], None)], "lm")


def _w_artist(p, r, it, t):
    f = p.F(max(9, int((r[3] - r[1]) * 0.78)), 400)
    p.live(r, (r[0], (r[1] + r[3]) / 2), [("artist", _fit(p, t["artist"] or "—", f, r[2] - r[0]), f,
                                            p.c[it["color"]], None)], "lm")


def _w_cover(p, r, it, t):
    sq = min(r[2] - r[0], r[3] - r[1])
    if p.rec is not None:                      # the deck draws the loaded track's own cover here
        p.rec.append({"kind": "cover", "box": (r[0], r[1], r[0] + sq, r[1] + sq)})
    art = V.art_square(sq)
    m = Image.new("L", (sq, sq), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, sq - 1, sq - 1), radius=min(p.r, sq // 2), fill=255)
    p.img.paste(art, (r[0], r[1]), m)


def _w_deck(p, r, it, t):
    c = p.c
    p.box(r, c["accent"])
    h = r[3] - r[1]
    cx = (r[0] + r[2]) / 2
    p.T((cx, r[1] + h * 0.42), "2", p.F(max(9, int(h * 0.5)), 600), fill=c["bg"], anchor="mm")
    if h >= 30:
        p.T((cx, r[3] - h * 0.17), "USB", p.F(7, 700), fill=c["bg"], anchor="mm")


def nav_rects(r):
    gap = 6
    ws = [1.2 if s == "tag list" else 1.0 for s in NAV]
    unit = (r[2] - r[0] - gap * 4) / sum(ws)
    x, out = r[0], []
    for wt in ws:
        out.append((int(x), r[1], int(x + unit * wt), r[3]))
        x += unit * wt + gap
    return out


def _w_nav(p, r, it, t):
    for s, rr in zip(NAV, nav_rects(r)):
        p.lit_button(rr, s)


def _w_beat(p, r, it, t):
    c = p.c
    cy = (r[1] + r[3]) / 2
    k = int(np.searchsorted(t["beat_ms"], t["pos"] * 1000.0, side="right")) - 1
    bar, beat = (k // 4 + 1, k % 4 + 1) if k >= 0 else (0, 0)
    f = p.F(max(10, int((r[3] - r[1]) * 0.7)), 500)
    s = f"{bar}.{beat}"
    p.live(r, (r[0], cy), [("beat", s, f, c["text"], None)], "lm")
    rad = max(2, min(6, (r[3] - r[1]) // 3))
    x = r[0] + p.d.textlength("888.8", font=f) + 12 + rad
    n = max(0, min(4, int((r[2] - x + rad) // (rad * 3))))
    if p.live_shape("dots", x=int(x), y=int(cy), r=int(rad), step=int(rad * 3), n=n,
                    on=c["accent"], off=c["panel2"], line=c["line"], bg=None):
        return
    for i in range(4):
        if x + rad > r[2]:
            break
        on = i < beat
        p.d.ellipse((x - rad, cy - rad, x + rad, cy + rad), fill=c["accent"] if on else c["panel2"],
                    outline=None if on else c["line"])
        x += rad * 3


def _w_waveform(p, r, it, t):
    if p.live_shape("waveform", box=tuple(r), **{k: it[k] for k in ("playhead", "zoom", "style", "played")}):
        return
    x0, y0, x1, y1 = r
    c, d = p.c, p.d
    w7 = t["w7"]
    n7 = len(w7)
    cy, half = (y0 + y1) // 2, (y1 - y0) // 2 - 4
    play_x = x0 + int((x1 - x0) * it["playhead"])
    ppx = (0.7, 1.4, 2.1, 2.8)[it["zoom"] - 1]
    cur = t["pos"] * 150.0
    xs = np.arange(x0, x1)
    idx = (cur + (xs - play_x) * ppx).astype(int)
    ok = (idx >= 0) & (idx < n7)
    e = np.zeros((len(xs), 3))
    e[ok] = w7[idx[ok]]
    bands = (c["low"], c["mid"], c["high"])
    for j, x in enumerate(xs):
        if not ok[j]:
            continue
        lay = V.layers(e[j])
        if it["style"] == "stack":         # 1500X: highs core, mids, lows outside (= deck maths)
            lo, mi, hi = (min(v / g, 1.2) for v, g in zip(lay, V.GAIN))   # = view_mockup.wave_strip
            h3 = hi ** 2.2 * V.X15_GAIN[2]
            h2 = h3 + mi ** 1.8 * V.X15_GAIN[1]
            h1 = h2 + lo ** 1.6 * V.X15_GAIN[0]
            for v, col in ((h1, c["low"]), (h2, c["mid"]), (h3, c["high"])):
                hh = int(min(v, 1.0) * half)
                if hh > 0:
                    d.line((x, cy - hh, x, cy + hh),
                           fill=_mix(c["bg"], col, it["played"]) if x < play_x else col)
            continue
        if it["style"] == "mono":
            lay, cols = [max(lay)], [c["mid"]]
        else:
            cols = bands
        for v, col in zip(lay, cols):
            hh = int(v * half * 0.82)
            if hh > 0:
                d.line((x, cy - hh, x, cy + hh),
                       fill=_mix(c["bg"], col, it["played"]) if x < play_x else col)
    for bn, _bpm, ms in t["beats"]:
        x = play_x + (ms / 1000.0 * 150 - cur) / ppx
        if x0 <= x < x1:
            L, col = (8, c["text"]) if bn == 1 else (4, c["dim"])
            d.line((x, y0, x, y0 + L), fill=col)
            d.line((x, y1 - L, x, y1), fill=col)
    for num, ms in sorted(t["cues"].items()):
        x = play_x + (ms / 1000.0 * 150 - cur) / ppx
        if x0 <= x < x1 - 16:
            col = CUE_COLS[(num - 1) % 8]
            d.line((x, y0 + 12, x, y1), fill=col)
            d.rounded_rectangle((x, y0 + 10, x + 16, y0 + 26), radius=min(4, p.r), fill=col)
            p.T((x + 8, y0 + 18), "ABCDEFGH"[num - 1], p.F(10, 700), fill=c["bg"], anchor="mm")
    for rr, a in ((4, 0.18), (2, 0.4)):
        d.rectangle((play_x - rr, y0, play_x + rr, y1), fill=_mix(c["bg"], c["accent"], a))
    d.rectangle((play_x - 1, y0, play_x + 1, y1), fill=c["high"])


def _w_overview(p, r, it, t):
    if p.live_shape("overview", box=tuple(r), tile=it["tile"]):
        if it["tile"]:
            p.box(r, p.c["panel"])
        return
    c, d = p.c, p.d
    x0, y0, x1, y1 = r
    if it["tile"]:
        p.box(r, c["panel"])
        x0, x1, y0, y1 = x0 + 4, x1 - 4, y0 + 3, y1 - 3
    ob, oh = y1 - 6, y1 - y0 - 10
    span = x1 - x0
    w6 = t["w6"]
    n6 = len(w6)
    play_ox = x0 + t["frac"] * span
    lo, mi, hi = w6[:, 2], w6[:, 0] * 0.45, w6[:, 1] * 0.25
    nt = max(float(np.percentile(lo + mi + hi, 98)), 1.0)
    base = c["panel"] if it["tile"] else c["bg"]
    for x in range(x0, x1):
        i = min(int((x - x0) / span * n6), n6 - 1)
        y = ob
        for v, col in ((lo[i], c["low"]), (mi[i], c["mid"]), (hi[i], c["high"])):
            y2 = max(ob - oh, y - v / nt * oh)
            if y - y2 >= 0.5:
                d.line((x, round(y2), x, round(y)), fill=_mix(base, col, 0.45) if x < play_ox else col)
            y = y2
    L = t["length"]
    for mnt in range(1, int(L // 60) + 1):
        x = x0 + mnt * 60 / L * span
        d.line((x, ob + 2, x, ob + 4), fill=c["dim"])
    for num, ms in sorted(t["cues"].items()):
        x = x0 + ms / 1000.0 / L * span
        d.rectangle((x - 1, y0 + 2, x + 1, ob), fill=CUE_COLS[(num - 1) % 8])
    d.rectangle((play_ox - 1, y0 + 1, play_ox + 1, y1 - 1), fill=c["high"])


SAMPLE = {"time": ("88:88", ".8"), "tempo": ("+88.88", "%"), "key": ("F#m", ""), "bpm": ("888", ".8")}


def _readout(p, r, it, label, main, small, col, chip=None, src=None, warn=False, chipsrc=None):
    """a number in a box: small label top-left, big number bottom-left"""
    c = p.c
    x0, y0, x1, y1 = r
    h = y1 - y0
    if it["tile"]:
        if src == "bpm" and p.rec is not None:
            p.rec.append(patch(p.img, lambda: p.box(r, c["panel"])))
        else:
            p.box(r, c["panel"])
        x0, x1 = x0 + 12, x1 - 10
    top = h >= 54 and it.get("label", True)
    if top:
        p.label((x0, y0 + 9), label, fill=col if it["accent"] else None)
        if chip and x1 - x0 > max(38, 9 * max(len(chip), 3)) + 46:
            def pill():
                p.pill((x1 - 8 - max(38, 9 * max(len(chip), 3)), y0 + 6, x1, y0 + 24), chip,
                       on=chip in ("master", "mt"), col=None, src=chipsrc)
            if src == "bpm" and p.rec is not None:
                p.rec.append(patch(p.img, pill))
            else:
                pill()
    base = y1 - max(8, int(h * 0.14))
    room = h - (30 if top else 10)
    sm, ss = SAMPLE[src]
    big = max(12, min(int(room * 1.05), int((x1 - x0) / max(len(sm) + len(ss) * 0.5, 1) * 1.7)))
    fb = p.F(big, 300)
    while big > 12 and p.d.textlength(sm, font=fb) + p.d.textlength(ss, font=p.F(big // 2, 300)) > x1 - x0:
        big -= 1
        fb = p.F(big, 300)
    numcol = col if it["accent"] else c["text"]
    wcol = c["warn"] if src == "time" else None
    segs = [(src, main, fb, numcol, wcol)]
    if small:
        fs = p.F(max(9, big // 2), 300)
        segs.append((src + "2" if small != "%" else "lit%", small, fs,
                     numcol if it["accent"] else c["dim"], wcol))
    band = (r[0], base - fb.size, r[2], min(r[3], base + max(4, fb.size // 4)))
    p.live(band, (x0, base), segs, "ls", warn=warn)
    if src == "key" and band[1] - y0 >= 35 and p.rec is not None:    # shifted: "(+2 from F#m)" over it
        p.live((x0 - 4, y0 + 22, r[2], y0 + 35), (x0 - 3, y0 + 32), [("keyfrom", "", p.F(11, 500), c["dim"], None)], "ls")
    elif src == "key" and top and x1 - x0 >= 80 and p.rec is not None:          # no room under the label: beside it
        p.live((x0 + 22, y0 + 7, r[2], y0 + 20), (x0 + 20, y0 + 16), [("keyfrom", "", p.F(10, 500), c["dim"], None)], "ls")


def _w_time(p, r, it, t):
    rem = t["rem"]
    warn = rem < 30
    col = p.c["accent"]
    _readout(p, r, it, "remaining", f"{int(rem // 60):02d}:{int(rem % 60):02d}",
             f".{int(rem % 1 * 10)}", col, src="time", warn=warn)
    if it["tile"] and r[3] - r[1] >= 40:
        x0, x1 = r[0] + 12, r[2] - 12
        if p.live_shape("bar", x0=x0, x1=x1, y0=r[3] - 7, y1=r[3] - 5, back=p.c["panel2"],
                        on=col, warn=p.c["warn"]):
            return
        p.d.rectangle((x0, r[3] - 7, x1, r[3] - 5), fill=p.c["panel2"])
        p.d.rectangle((x0, r[3] - 7, x0 + int((x1 - x0) * t["frac"]), r[3] - 5),
                      fill=p.c["warn"] if warn else col)


def _w_tempo(p, r, it, t):
    _readout(p, r, it, "tempo", t.get("tempo", "+0.00"), "%", p.c["accent"], src="tempo")
    if r[3] - r[1] < 54 or not it.get("label", True):
        return
    x1 = r[2] - (10 if it["tile"] else 2)
    rng = (x1 - 44, r[1] + 6, x1, r[1] + 24)          # tempo range
    p.pill(rng, "", frame_only=True)
    p.live((rng[0] + 3, rng[1] + 2, rng[2] - 2, rng[3] - 1), ((rng[0] + rng[2]) / 2, (rng[1] + rng[3]) / 2 + 1),
           [("range", "±10", p.F(10, 700), p.c["text"], None)], "mm")
    mt = (rng[0] - 34, r[1] + 6, rng[0] - 4, r[1] + 24)
    lx = r[0] + (12 if it["tile"] else 0) + p.d.textlength("TEMPO", font=p.F(9, 600)) + 10
    if mt[0] >= lx:
        p.pill(mt, "", frame_only=True)
        on = t.get("mt", True)
        p.live(mt, ((mt[0] + mt[2]) / 2, (mt[1] + mt[3]) / 2 + 1),
               [("mt", "MT", p.F(10, 700), p.c["accent"] if on else p.c["dim"], p.c["dim"])], "mm")


def _w_key(p, r, it, t):
    _readout(p, r, it, "key", t["key"] or "—", "", p.c["accent"], chip=_camelot(t["key"]) or "—",
             src="key", chipsrc="camelot")


def _w_bpm(p, r, it, t):
    bs = f"{t['bpm']:.1f}"
    _readout(p, r, it, "bpm", bs[:-2], bs[-2:], p.c["accent"], chip="master", src="bpm")


LIT_COL = {"quantize": "warn", "vinyl brake": "warn", "slip": "accent", "master": "accent"}


def _w_button(p, r, it, t):
    p.lit_button(r, it["which"], preview_lit=it["lit"])


def _w_player(p, r, it, t):
    """PLAYER + this deck's number"""
    p.box(r, p.c["panel"])
    h = r[3] - r[1]
    p.T(((r[0] + r[2]) / 2, r[1] + h * 0.22), "PLAYER", p.F(max(8, h // 6), 600), fill=p.c["dim"], anchor="mm")
    p.live((r[0] + 3, int(r[1] + h * 0.36), r[2] - 2, r[3] - 2), ((r[0] + r[2]) / 2, r[1] + h * 0.66),
           [("player", "1", p.F(max(10, int(h * 0.5)), 300), p.c["text"], None)], "mm")


def _w_track(p, r, it, t):
    """TRACK + the number of the loaded track"""
    h = r[3] - r[1]
    p.T((r[0], r[1] + h * 0.18), "TRACK", p.F(max(8, h // 6), 600), fill=p.c["dim"], anchor="lm")
    p.live((r[0], int(r[1] + h * 0.34), r[2], r[3]), (r[0], r[3] - max(8, int(h * 0.14))),
           [("trackno", "01", p.F(max(10, int(h * 0.55)), 300), p.c["text"], None)], "ls")


def menu_rows(spec, r):
    """what a menu icon at r holds: [(control, rect)] for every touch button the
    design leaves out, and the list's rect. Drops down (or up) from the icon."""
    have = _placed(spec)
    names = [k for k in CONTROLS if k not in have and k != "needle"]
    if not names:
        return [], None
    down = r[1] < H // 2
    room = (H - 14 - r[3]) if down else r[1] - 4
    n = len(names)
    cols = next((c for c in (1, 2, 3) if -(-n // c) * 30 <= room), 3)
    rows = -(-n // cols)
    rh = min(36, room // rows)
    w = 176
    x0 = min(max(2, r[2] - w * cols if r[0] + r[2] > W else r[0]), W - 3 - w * cols)
    y0 = r[3] + 2 if down else r[1] - 3 - rows * rh
    out = [(k, (x0 + 1 + (i // rows) * w, y0 + 1 + (i % rows) * rh, x0 + (i // rows + 1) * w, y0 + (i % rows + 1) * rh))
           for i, k in enumerate(names)]
    return out, (x0, y0, x0 + w * cols + 1, y0 + rows * rh + 1)


def _w_burger(p, r, it, t):
    """the menu icon; its list = every touch button that is not on the screen"""
    cx, cy, u = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2, max(3, min(9, (r[3] - r[1]) // 5))
    for k in (-1, 0, 1):
        p.d.line((cx - 1.6 * u, cy + k * u, cx + 1.6 * u, cy + k * u), fill=p.c["text"], width=2)
    if p.rec is None:
        return
    items, box = menu_rows(p.s, r)
    if not items:
        return
    bx0, by0, bx1, by1 = box
    img = Image.new("RGB", (bx1 - bx0 + 1, by1 - by0 + 1), p.c["panel"])
    q = Painter(p.s, img)
    q.d.rectangle((0, 0, bx1 - bx0, by1 - by0), outline=p.c["line"])

    def row(dd, a, k, on):
        z = Painter(p.s, img if dd is None else dd)
        col = p.c[LIT_COL.get(k, "accent")] if on else p.c["text"]
        z.d.rectangle(a, fill=p.c["panel"])
        z.d.line((a[0] + 8, a[3], a[2] - 8, a[3]), fill=p.c["line"])
        y = (a[1] + a[3]) / 2
        s = {"call <": "call / 1/2x", "call >": "call / 2x", "time": "time / auto cue"}.get(k, k)
        z.T((a[0] + 14, y), s.upper() if p.s["caps"] else s.capitalize(), z.F(13, 600), fill=col, anchor="lm")
        if k in ("call <", "call >"):
            m, e = a[2] - 24, -1 if k == "call <" else 1
            z.d.polygon([(m + 7 * e, y), (m - 6 * e, y - 7), (m - 6 * e, y + 7)], fill=col)
        elif on:
            z.d.ellipse((a[2] - 24, y - 4, a[2] - 16, y + 4), fill=col)
    for k, a in items:
        row(None, (a[0] - bx0, a[1] - by0, a[2] - bx0, a[3] - by0), k, False)
        sub = Image.new("RGB", (a[2] - a[0] + 1, a[3] - a[1] + 1), p.c["panel"])
        row(sub, (0, 0, a[2] - a[0], a[3] - a[1]), k, True)
        p.rec.append({"kind": "button", "which": k, "box": a, "lit": sub})
    p.rec.append({"kind": "menu", "burger": (r[0] - 6, max(0, r[1] - 6), r[2] + 6, r[3] + 6), "panel": box, "img": img,
                  "items": [k for k, _ in items]})


# type -> (label, drawer, min w, min h, default w, default h, options)
#   options: name -> ("bool"|"color"|"num lo hi"|"choice a b c"|"text n", default)
WIDGETS = {
    "panel": ("Box", _w_panel, 8, 8, 200, 100, {"color": ("color", "panel")}),
    "line": ("Line", _w_line, 1, 1, 400, 2, {"color": ("color", "dim")}),
    "text": ("Your text", _w_text, 20, 10, 200, 24,
             {"text": ("text 24", "MY DECK"), "color": ("color", "text"),
              "weight": ("num 100 900", 600), "align": ("choice left center right", "left"),
              "caps": ("bool", True)}),
    "title": ("Track title", _w_title, 60, 12, 360, 22, {"color": ("color", "text")}),
    "artist": ("Artist", _w_artist, 60, 10, 300, 16, {"color": ("color", "dim")}),
    "cover": ("Cover art", _w_cover, 16, 16, 40, 40, {}),
    "deck": ("Deck badge", _w_deck, 20, 20, 36, 36, {}),
    "player": ("Player number", _w_player, 40, 36, 82, 66, {}),
    "track": ("Track number", _w_track, 40, 30, 72, 62, {}),
    "nav": ("Menu buttons", _w_nav, 200, 18, 370, 28, {}),
    "burger": ("Menu icon (holds the buttons you leave out)", _w_burger, 28, 24, 44, 40, {}),
    "beat": ("Bar and beat", _w_beat, 60, 12, 140, 20, {}),
    "waveform": ("Waveform", _w_waveform, 120, 40, 800, 220,
                 {"playhead": ("num 0.15 0.85", 0.33), "zoom": ("num 1 4", 2),
                  "style": ("choice bands mono stack", "bands"), "played": ("num 0.15 1", 0.42)}),
    "overview": ("Whole-track overview", _w_overview, 120, 16, 784, 50, {"tile": ("bool", True)}),
    "time": ("Time left", _w_time, 70, 24, 280, 90, {"tile": ("bool", True), "accent": ("bool", False),
                                                    "label": ("bool", True)}),
    "tempo": ("Tempo", _w_tempo, 70, 24, 170, 90, {"tile": ("bool", True), "accent": ("bool", False),
                                                  "label": ("bool", True)}),
    "key": ("Key", _w_key, 50, 24, 110, 90, {"tile": ("bool", True), "accent": ("bool", False),
                                            "label": ("bool", True)}),
    "bpm": ("BPM", _w_bpm, 70, 24, 190, 90, {"tile": ("bool", True), "accent": ("bool", True),
                                            "label": ("bool", True)}),
    "button": ("Touch button", _w_button, 28, 18, 150, 30,
               {"which": ("choice " + "|".join(BUTTONS), "slip"), "lit": ("bool", False)}),
}


def clean_items(items):
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_ITEMS:
        raise SpecError(f"items: 1..{MAX_ITEMS} pieces")
    out, count = [], {}
    for i, it in enumerate(items):
        f = f"items[{i}]"
        if not isinstance(it, dict) or it.get("type") not in WIDGETS:
            raise SpecError(f"{f}.type must be one of " + ", ".join(WIDGETS))
        typ = it["type"]
        count[typ] = count.get(typ, 0) + 1
        if typ in ONCE and count[typ] > 1:
            raise SpecError(f"only one {typ} on a screen")
        _lbl, _fn, mw, mh, _dw, _dh, opts = WIDGETS[typ]
        extra = set(it) - {"type", "x", "y", "w", "h"} - set(opts)
        if extra:
            raise SpecError(f"{f}: unknown fields " + ", ".join(sorted(extra)))
        o = {"type": typ,
             "x": _num(it.get("x", 0), 0, W - mw, f + ".x", True),
             "y": _num(it.get("y", 0), 0, H - mh, f + ".y", True)}
        o["w"] = _num(it.get("w", mw), mw, W - o["x"], f + ".w", True)
        o["h"] = _num(it.get("h", mh), mh, H - o["y"], f + ".h", True)
        for k, (kind, dflt) in opts.items():
            v = it.get(k, dflt)
            if kind == "bool":
                o[k] = bool(v)
            elif kind == "color":
                if v not in ROLES:
                    raise SpecError(f"{f}.{k} must be one of " + ", ".join(ROLES))
                o[k] = v
            elif kind.startswith("num"):
                lo, hi = map(float, kind.split()[1:])
                o[k] = _num(v, lo, hi, f"{f}.{k}", integer=float(dflt).is_integer() and k != "played")
            elif kind.startswith("choice"):
                ch = kind.split(" ", 1)[1].replace("|", " |").split(" |") if "|" in kind else kind.split()[1:]
                if v not in ch:
                    raise SpecError(f"{f}.{k} must be one of " + ", ".join(ch))
                o[k] = v
            elif kind.startswith("text"):
                n = int(kind.split()[1])
                if not isinstance(v, str) or len(v) > n or not v.isprintable():
                    raise SpecError(f"{f}.{k}: up to {n} letters")
                o[k] = v
        out.append(o)
    return out


def to_items(spec):
    """a stacked (blocks) screen -> the same screen as free pieces, so a
    ready-made design can be the starting point of a from-scratch edit"""
    spec = clean(spec)
    if "items" in spec:
        return spec
    items = []
    for b, y0, y1 in layout(spec):
        h = y1 - y0
        t = b["type"]
        if t == "header":
            sq = h - 14
            items.append({"type": "player", "x": 8, "y": y0 + 7, "w": max(sq, 40), "h": max(sq, 36)})
            sq = max(sq, 40)
            x = 16 + sq
            if b["cover"]:
                items.append({"type": "cover", "x": x, "y": y0 + 7, "w": sq, "h": sq})
                x += sq + 10
            right = 788 - (370 + 30 if b["nav"] else 0)
            ts = max(14, int(h * 0.36))
            items.append({"type": "title", "x": x, "y": y0 + 4, "w": right - x, "h": ts + 6})
            items.append({"type": "artist", "x": x, "y": y0 + 6 + ts, "w": right - x, "h": 16})
            if b["nav"]:
                items.append({"type": "nav", "x": 418, "y": y0 + 11, "w": 370, "h": h - 22})
        elif t == "beatbar":
            items.append({"type": "beat", "x": 12, "y": y0 + 2, "w": 160, "h": h - 4})
        elif t == "waveform":
            items.append({"type": "waveform", "x": 0, "y": y0, "w": W, "h": h,
                          **{k: b[k] for k in ("playhead", "zoom", "style", "played")}})
        elif t == "tiles":
            ws = [WEIGHT[i] for i in b["items"]]
            gap, total, x = 8, 784 - 8 * (len(b["items"]) - 1), 8
            for name, wt in zip(b["items"], ws):
                w = int(total * wt / sum(ws))
                it = {"type": name, "x": x, "y": y0, "w": w, "h": h}
                if name != "track":
                    it["accent"] = name == "bpm"
                items.append(it)
                x += w + gap
        elif t == "overview":
            items.append({"type": "overview", "x": 8, "y": y0 + 2, "w": 784, "h": h - 4})
        elif t == "buttons":
            for s, r in button_rects(y0, y1):
                items.append({"type": "button", "x": r[0], "y": r[1], "w": r[2] - r[0], "h": r[3] - r[1],
                              "which": s})
    out = {k: v for k, v in spec.items() if k != "blocks"}
    out["items"] = clean_items(items)
    return out


BLANK = {"name": "blank", "font": "outfit", "radius": 10, "caps": True,
         "colors": DEFAULT["colors"],
         "items": [{"type": "waveform", "x": 0, "y": 120, "w": 800, "h": 240}]}


def widget_meta():
    """what the app's editor needs to know about each piece"""
    out = {}
    for k, (lbl, _fn, mw, mh, dw, dh, opts) in WIDGETS.items():
        o = {}
        for n, (kind, dflt) in opts.items():
            if kind.startswith("choice"):
                ch = kind.split(" ", 1)[1].split("|") if "|" in kind else kind.split()[1:]
                o[n] = {"kind": "choice", "choices": ch, "default": dflt}
            elif kind.startswith("num"):
                lo, hi = map(float, kind.split()[1:])
                o[n] = {"kind": "num", "min": lo, "max": hi, "default": dflt}
            elif kind.startswith("text"):
                o[n] = {"kind": "text", "max": int(kind.split()[1]), "default": dflt}
            else:
                o[n] = {"kind": kind, "default": dflt}
        out[k] = {"label": lbl, "minw": mw, "minh": mh, "w": dw, "h": dh, "opts": o}
    return out


_DEMO = {}


def _tags(path):
    import subprocess
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags=title,artist",
                              "-of", "default=nw=1", path], capture_output=True, text=True,
                             timeout=20).stdout
    except Exception:
        return {}
    return {k.split(":")[-1].lower(): v for k, _, v in
            (ln.partition("=") for ln in out.splitlines()) if v}


def demo_track(anlz_dir=None, key="Am"):
    """the mock renderer's test track (a real analysed track on the stick)"""
    d = anlz_dir or V.DEF_DIR
    if d not in _DEMO:
        w7, w6, beats, cues, path = V.load(d)
        V.set_track(w7, w6)
        base = os.path.splitext(os.path.basename(path or "track"))[0]
        artist, _, title = base.partition(" - ")
        tags = _tags(path)
        title, artist = tags.get("title") or title, tags.get("artist") or artist
        lo = np.convolve(w7[:, 2], np.ones(1200) / 1200, "valid")
        pos = float(np.argmax(lo)) / 150.0 + 1.0
        _DEMO[d] = (w7, w6, beats, cues, title or base, artist, pos, beats[0][1] / 100.0)
    w7, w6, beats, cues, title, artist, pos, bpm = _DEMO[d]
    V.set_track(w7, w6)
    return track(w7, w6, beats, cues, title, artist, pos, bpm, key)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("spec", nargs="?", help="spec .json or a preset name")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    if a.spec and os.path.isfile(a.spec):
        spec = json.load(open(a.spec))
    else:
        spec = PRESETS.get(a.spec or "studio")
        if spec is None:
            sys.exit("unknown preset; have " + ", ".join(PRESETS))
    try:
        img = render(spec, demo_track())
    except SpecError as e:
        sys.exit(f"spec: {e}")
    out = a.out or os.path.join(os.path.dirname(HERE), "screenshots/view_mockup",
                                f"screen_{clean(spec)['name']}.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.save(out)
    print(out)


if __name__ == "__main__":
    main()
