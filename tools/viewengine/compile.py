#!/usr/bin/env python3
"""compile.py -- a Studio screen design -> the data blob the deck's view
engine (ve.c) draws. See docs/VIEW_ENGINE.md.

    .venv/bin/python tools/viewengine/compile.py SPEC.json|preset OUT.bin [--png PREVIEW]

Blob (little endian, offsets from the blob start):
  header  'VE01' u32 version u32 total
          u32 bg_off  u32 nfield  u32 field_off  u32 natlas  u32 atlas_off
          u32 wave_off u32 ov_off  u32 bg565  u32 flags
  bg      u32 rowoff[480] (from bg_off), rows = (u16 count, u16 colour)
          runs covering 800 px -- every still part of the design
  field   32 B: u8 kind (1 text 2 bar 3 dots) u8 ax ('l','r','m','p')
          u8 nseg u8 tab  i16 x i16 y  i16 bx0 by0 bx1 by1 (clear box)
          seg[3] x (u8 src u8 atlas u16 col u16 wcol) = 18 B, 2 B pad
          bar:  box = the bar, segs[0] col back, wcol on, segs[1] col warn
          dots: x = first centre, y = centre, bx0 = radius, bx1 = step,
                by0 = count, segs[0] col on, wcol off, segs[1] col outline
  atlas   u32 bits_off u8 asc u8 desc u8 tabadv u8 pad, 96 x 8 B glyphs
          (chars 32..126 + 127 = ellipsis/dash): u16 off(px/4 units? no:
          pixel index) high bits in u8 hi, u8 w u8 h i8 dx i8 dy u8 adv
          -> exact layout in pack_atlas(); 2-bit alpha, 4 px per byte
  wave    i16 x0 y0 x1 y1  (0 = no waveform piece: stock layer hidden)
  ov      i16 x0 y0 x1 y1
"""
import json
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [TOOLS]
import screen_spec as S        # noqa: E402

W, H = S.W, S.H
SRC = {"title": 1, "artist": 2, "beat": 3, "time": 4, "time2": 5, "tempo": 6, "lit%": 7,
       "key": 8, "camelot": 9, "bpm": 10, "bpm2": 11, "mt": 12, "len": 13, "ms3": 14,
       "clock": 15, "cuebars": 16, "cuetime": 24, "range": 17, "player": 18, "trackno": 19, "peer": 20, "peerbpm": 21, "loop": 22, "keyfrom": 23, "fxname": 48, "fxx": 49, "fxy": 50, "fxst": 51, "fxdepth": 52,
       **{f"cl{i}": 30 + i for i in range(3)}, **{f"ct{i}": 33 + i for i in range(3)}, "cpage": 36,
       **{f"js{i}": 37 + i for i in range(6)}, "kl": 43, "km": 44, "kr": 45, "koff": 46, "khint": 47,
       "bunum": 53, "bulab": 54, "buname": 55, "budesc": 56, **{f"fxp{i}": 57 + i for i in range(4)}, **{f"fxs{i}": 61 + i for i in range(4)}}
NUMERIC = {"beat", "time", "time2", "tempo", "bpm", "bpm2", "len", "ms3", "clock", "cuebars", "cuetime",
           "player", "trackno", "peerbpm"}
CHARSET = {
    "title": "".join(chr(c) for c in range(32, 127)),
    "artist": "".join(chr(c) for c in range(32, 127)),
    "beat": "0123456789.",
    "time": "0123456789:-", "time2": "0123456789.",
    "tempo": "0123456789+-.", "lit%": "%",
    "key": "ABCDEFGm#b-0123456789d", "keyfrom": " (+-from).ABCDEFG#b0123456789d", "camelot": "0123456789AB-",
    "bpm": "0123456789-", "bpm2": "0123456789.", "mt": "MT",
    "len": "0123456789:-", "ms3": "0123456789.",
    "clock": "0123456789:", "cuebars": "0123456789.-", "cuetime": "0123456789:",
    "range": "0123456789~WIDE", "player": "0123456789", "trackno": "0123456789", "peer": "01234-", "peerbpm": "0123456789.-",
    **{f"cl{i}": "ABCDEFGH" for i in range(3)}, **{f"ct{i}": "0123456789:.EMPTY" for i in range(3)},
    "cpage": "A-CDFGH", "loop": "LOP", **{f"js{i}": "0123456789" for i in range(6)},
    "kl": "ABCDEFGm#b-+.0123456789d", "km": "ABCDEFGm#b-0123456789d", "kr": "ABCDEFGm#b-+.0123456789d", "koff": "0123456789+-.",
    "khint": "TAP TO RESETURNMONOTINSTALLED .01",
    **{k: "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/-%. " for k in ("fxname", "fxx", "fxy", "fxst", "fxdepth", "buname", "budesc", "fxp0", "fxp1", "fxp2", "fxp3", "fxs0", "fxs1", "fxs2", "fxs3")},
    "bunum": "0123456789DROP", "bulab": "BEATS RLFO",
}
# PERFORM: stock buttons whose lit look we follow (never touch zones of their
# own: zone 99). Order fixed: REC must stay 0 (ve.c REC_CTL).
PV_STOCK = {"rec": (460, 232, 78, 63), "cue call": (538, 232, 78, 63),
            **{f"loop{i}": (116 + 84 * i, 154, 80, 53) for i in range(6)},
            "rev": (18, 76, 68, 53), "mem": (715, 232, 67, 53),
            "call<": (642, 154, 70, 53), "call>": (712, 154, 70, 53)}
ELLIPSIS = 127


# ---- DAY MODE (2026-12-20, Reddit: "start from 1500X / 3000 and make a day
# mode"): any look, built-in or own, in a light version. One colour rule for
# the still picture and every colour of the blob: greys flip (black -> white,
# white -> dark grey), real colours keep their hue and get a little deeper so
# they still read on white. Asked for as "LOOK+day" (or "day": true in a design).
DAY = False


def dayc(rgb):
    import colorsys
    r, g, b = (v / 255 for v in rgb[:3])
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if s < 0.22 or l < 0.13 or l > 0.94:                 # grey: flip the lightness
        l = 1 - l * 0.86
        s *= 0.5
    elif l > 0.45:                                       # a colour: a bit deeper
        l = 0.45 + (l - 0.45) * 0.45
    q = colorsys.hls_to_rgb(h, l, s)
    return tuple(int(round(v * 255)) for v in q) + tuple(rgb[3:4])


def day_img(img):
    """the whole picture through dayc (by colour: a screen has few)"""
    from PIL import Image
    import numpy as np
    a = np.asarray(img.convert("RGB"))
    flat = a.reshape(-1, 3)
    u, inv = np.unique(flat, axis=0, return_inverse=True)
    m = np.array([dayc(tuple(int(x) for x in c))[:3] for c in u], dtype=np.uint8)
    out = m[inv.reshape(-1)].reshape(a.shape)
    # white text on a coloured button (USB, a lit tab) stays white
    f = a.astype(np.int32)
    mx, mn = f.max(-1), f.min(-1)
    sat = mx - mn > 90
    def near(mask, k=4):                                # share of the 9x9 around each pixel
        c = np.pad(mask.astype(np.int32), k).cumsum(0).cumsum(1)
        c = np.pad(c, ((1, 0), (1, 0)))
        w = 2 * k + 1
        return (c[w:, w:] - c[:-w, w:] - c[w:, :-w] + c[:-w, :-w]) / (w * w)
    # lettering ON a coloured button (white on red, black on lime): the whole
    # letter with its soft edge as it was, not half of it (2026-12-22)
    def beside(m, ax, n=22):                            # a coloured pixel within n on both sides
        lo = hi = np.zeros_like(m)
        for k in range(1, n + 1):
            lo = lo | np.roll(m, k, ax)
            hi = hi | np.roll(m, -k, ax)
        return lo & hi
    if sat.any():
        full = (mx > 100) & sat
        keep = ~full & beside(full, 0) & beside(full, 1) & (near(full, 9) > 0.45)
        out[keep] = a[keep]
    # the soft edge of coloured text on black (a dark shade of the colour):
    # the same shade over white, not a dark blot
    edge = (mx - mn > 25) & (mx < 170)
    if edge.any():
        edge &= ~keep if sat.any() else True
        edge &= near(mx < 30) > 0.35
        if edge.any():
            al = (mx[edge] / 255.0)[:, None] ** 0.8
            full = f[edge] * (255.0 / np.maximum(mx[edge], 1))[:, None]
            out[edge] = np.clip(255 * (1 - al) + full * 0.85 * al, 0, 255).astype(np.uint8)
    return Image.fromarray(out)


def day_of(view):
    """("1500x+day" | design with "day") -> (view without it, day?)"""
    if isinstance(view, str) and view.endswith("+day"):
        return view[:-4], True
    if isinstance(view, dict) and view.get("day"):
        return {k: v for k, v in view.items() if k != "day"}, True
    return view, False


class day_on:
    """with day_on(True): ... -- compile in the light version"""
    def __init__(self, on):
        self.on = on

    def __enter__(self):
        global DAY
        self.was, DAY = DAY, bool(self.on) or DAY

    def __exit__(self, *a):
        global DAY
        DAY = self.was


WCOL = None                              # own low / mid / high for the waveforms


def wave_of(view):
    """"1500x@ff2020-ffa000-40c0ff" -> ("1500x", (low, mid, high)); a built-in
    look with the user's own 3-band colours (2026-12-22)"""
    if not isinstance(view, str) or "@" not in view:
        return view, None
    v, _, h = view.partition("@")
    p = h.split("-")
    if len(p) != 3 or any(len(x) != 6 or set(x) - set("0123456789abcdef") for x in p):
        raise ValueError(f"waveform colours of {view!r}: three colours like ff2020-ffa000-40c0ff")
    return v, tuple(tuple(int(x[i:i + 2], 16) for i in (0, 2, 4)) for x in p)


class wave_on:
    """with wave_on(cols): ... -- compile with these waveform colours"""
    def __init__(self, cols):
        self.cols = cols

    def __enter__(self):
        global WCOL
        self.was, WCOL = WCOL, self.cols

    def __exit__(self, *a):
        global WCOL
        WCOL = self.was


def _c565_raw(rgb):
    r, g, b = rgb[:3]
    return (r >> 3) << 11 | (g >> 2) << 5 | b >> 3


def c565(rgb):
    if DAY:
        rgb = dayc(rgb)
    r, g, b = rgb[:3]
    return (r >> 3) << 11 | (g >> 2) << 5 | b >> 3


class RecPainter(S.Painter):
    pass


def record(spec):
    """render the still parts + record the live ones"""
    spec = S.to_items(S.clean(spec))
    img = Image.new("RGB", (W, H), S._rgb(spec["colors"]["bg"]))
    p = S.Painter(spec, img)
    p.rec = []
    t = S.demo_track()
    S.V.TRACK_PATH[0] = None        # the deck cannot show cover pictures yet: plain tile
    for it in spec["items"]:
        S.WIDGETS[it["type"]][1](p, (it["x"], it["y"], it["x"] + it["w"], it["y"] + it["h"]), it, t)
    return spec, img, p


# -------------------------------------------------------------- atlases --
def glyphs(p, size, weight, chars, tab):
    """2-bit glyphs for one (size, weight): [(code, w, h, dx, dy, adv, alpha)]"""
    f = p.F(size, weight)
    if hasattr(f, "glyph"):                    # drawn letters (viewstyles.py: LCD digits, dots)
        asc, desc = f.getmetrics()
        tabadv = int(round(f.getlength("8"))) if tab else 0
        return asc, desc, tabadv, [(ord(ch), *f.glyph("…" if ord(ch) == ELLIPSIS else "±" if ch == "~" else ch))
                                   for ch in sorted(set(chars)) + [chr(ELLIPSIS)]]
    big = f._mk(size * 4)
    asc, desc = f.getmetrics()
    tabadv = int(round(f.getlength("8"))) if tab else 0
    out = []
    want = sorted(set(chars)) + [chr(ELLIPSIS)]
    for ch in want:
        real = "…" if ord(ch) == ELLIPSIS else ("±" if ch == "~" else ch)
        adv = f.getlength(real)
        if tab and ch.isdigit():
            adv = tabadv
        box = big.getbbox(real, anchor="ls")
        if box is None or box[2] <= box[0]:
            out.append((ord(ch), 0, 0, 0, 0, int(round(adv)), b""))
            continue
        x0, y0 = box[0] // 4 - 1, box[1] // 4 - 1
        x1, y1 = -(-box[2] // 4) + 1, -(-box[3] // 4) + 1
        im = Image.new("L", ((x1 - x0) * 4, (y1 - y0) * 4), 0)
        ImageDraw.Draw(im).text((-x0 * 4, -y0 * 4), real, font=big, fill=255, anchor="ls")
        a = np.asarray(im.resize((x1 - x0, y1 - y0), Image.BOX), np.float32)
        q = np.clip(np.round(a / 85.0), 0, 3).astype(np.uint8)
        gw, gh = x1 - x0, y1 - y0
        if tab and ch.isdigit():               # centre in the fixed advance
            x0 += int(round((tabadv - f.getlength(real)) / 2))
        out.append((ord(ch), gw, gh, x0, y0, int(round(adv)), q))
    return asc, desc, tabadv, out


def pack_atlas(asc, desc, tabadv, gl):
    """header 8 B + 96 entries x 8 B + bits. entry: u16 bitoff_lo,
    u8 bitoff_hi, u8 w, u8 h, i8 dx, i8 dy, u8 adv (bitoff in pixels)"""
    ents = [None] * 96
    bits = []
    npx = 0
    for code, w, h, dx, dy, adv, q in gl:
        i = code - 32
        if not 0 <= i < 96:
            continue
        ents[i] = (npx, w, h, dx, dy, adv)
        if w and h:
            bits.extend(q.reshape(-1).tolist())
            npx += w * h
    bits += [0] * (-len(bits) % 4)
    packed = bytes(bits[i] | bits[i + 1] << 2 | bits[i + 2] << 4 | bits[i + 3] << 6
                   for i in range(0, len(bits), 4))
    head = struct.pack("<IBBBB", 0, asc, desc, tabadv, 0)
    body = b""
    for e in ents:
        if e is None:
            body += b"\0" * 8
        else:
            off, w, h, dx, dy, adv = e
            assert off < 1 << 24 and w < 256 and h < 256 and -128 <= dx < 128 and -128 <= dy < 128
            body += struct.pack("<HBBBbbB", off & 0xFFFF, off >> 16, w, h, dx, dy, min(adv, 255))
    return head, body, packed


# ------------------------------------------------------------ background --
def rle(img):
    a = np.asarray(img.convert("RGB")).astype(np.uint32)
    px = (a[..., 0] >> 3) << 11 | (a[..., 1] >> 2) << 5 | (a[..., 2] >> 3)
    rows, offs, pos, same = [], [], 0, {}
    for y in range(H):
        r = px[y]
        out = bytearray()
        x = 0
        while x < W:
            c = r[x]
            n = 1
            while x + n < W and r[x + n] == c and n < 0xFFFF:
                n += 1
            out += struct.pack("<HH", n, int(c))
            x += n
        out = bytes(out)
        if out not in same:                     # identical rows share their bytes
            same[out] = pos
            rows.append(out)
            pos += len(out)
        offs.append(same[out])
    return struct.pack("<480I", *[4 * 480 + o for o in offs]) + b"".join(rows)


# -------------------------------------------------- waveform / overview --
PPX_Q8 = (179, 358, 538, 717)        # 0.7 1.4 2.1 2.8 entries (1/150 s) per pixel


def _mixc(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def wave_block(rec, c):
    """48 B: box, playhead x in the box, ppx Q8, style, played 0..255,
    colours bg low mid high, played low mid high, beat, bar, head, glow1, glow2"""
    if not rec:
        return b"\0" * 48
    x0, y0, x1, y1 = rec["box"]
    pl = rec["played"]
    pc = rec.get("pcols") or [_mixc(c["bg"], c["low"], pl), _mixc(c["bg"], c["mid"], pl),
                              _mixc(c["bg"], c["high"], pl)]
    cols = [c["bg"], c["low"], c["mid"], c["high"], *pc,
            c["dim"], c["text"], c["high"], _mixc(c["bg"], c["accent"], 0.4), _mixc(c["bg"], c["accent"], 0.18)]
    ppx = int(round(rec["ppx"] * 256)) if rec.get("ppx") else PPX_Q8[rec["zoom"] - 1]
    opt = (int(round(rec["size"] * 256)) & 0x3FF) if rec.get("size") else 0
    if rec.get("exact"):
        opt |= 0x8000                       # one data entry per column, as the CDJ previews
    b = struct.pack("<4hHHBBH", x0, y0, x1, y1, int((x1 - x0) * rec["playhead"]),
                    ppx, {"mono": 1, "stack": 2}.get(rec["style"], 0), int(pl * 255), opt)
    b += struct.pack("<12H", *[c565(v) for v in cols])
    return b + b"\0" * (48 - len(b))


def ov_block(rec, c):
    """32 B: box, tile, colours base low mid high, played low mid high, head, tick"""
    if not rec:
        return b"\0" * 32
    x0, y0, x1, y1 = rec["box"]
    base = c["panel"] if rec["tile"] else c["bg"]
    pc = rec.get("pcols") or [_mixc(base, c["low"], 0.45), _mixc(base, c["mid"], 0.45),
                              _mixc(base, c["high"], 0.45)]
    cols = [base, c["low"], c["mid"], c["high"], *pc, c.get("head", c["high"]), c["dim"]]
    b = struct.pack("<4hBBBB", x0, y0, x1, y1, 1 if rec["tile"] else 0, rec.get("style", 0), 0, 0)
    b += struct.pack("<9H", *[c565(v) for v in cols])
    return b + b"\0" * (32 - len(b))


# ------------------------------------------------------------- controls --
def rle_rect(img):
    if DAY:
        img = day_img(img)
    """a small picture: u16 w, u16 h, u32 rowoff[h] (from the picture start),
    rows of (u16 count, u16 colour) runs"""
    a = np.asarray(img.convert("RGB")).astype(np.uint32)
    px = (a[..., 0] >> 3) << 11 | (a[..., 1] >> 2) << 5 | (a[..., 2] >> 3)
    h, w = px.shape
    head = 4 + 4 * h
    rows, offs, pos, same = [], [], head, {}
    for y in range(h):
        r = px[y]
        out = bytearray()
        x = 0
        while x < w:
            c = r[x]
            n = 1
            while x + n < w and r[x + n] == c:
                n += 1
            out += struct.pack("<HH", n, int(c))
            x += n
        out = bytes(out)
        if out not in same:                     # identical rows share their bytes
            same[out] = pos
            rows.append(out)
            pos += len(out)
        offs.append(same[out])
    b = struct.pack("<HH", w, h) + struct.pack(f"<{h}I", *offs) + b"".join(rows)
    return b + b"\0" * (-len(b) % 4)


def controls_block(have, p, base):
    """u32 n, n x 24 B {u8 zone, u8 pad, i16 stock x y w h, i16 design x y w h,
    u32 lit picture offset (0 = none)}, then the pictures. Touch zones move
    to the design; the deck's lit state is read from its own button picture."""
    lit = {r["which"]: r for r in p.rec if r["kind"] == "button"}
    inmenu = {k for r in p.rec if r["kind"] == "menu" for k in r["items"]}
    ents, pics = [], b""
    names = [k for k in S.CONTROLS if k in have]
    extra = list(PV_STOCK.values()) if any(r["kind"] == "item" for r in p.rec) else []
    head = 4 + 24 * (len(names) + len(extra))
    for r in extra:
        ents.append(struct.pack("<BBhhhhhhhhHI", 99, 0, *r, 0, 0, 0, 0, 0, 0))
    for k in names:
        zone, (sx, sy, sw, sh) = S.CONTROLS[k]
        x0, y0, x1, y1 = have[k]
        x0, y0 = max(x0, 2), max(y0, 2)         # MASTER TEMPO / SYNC / MASTER keys arrive as a touch at 0,0
        off = 0
        if k in lit:
            off = base + head + len(pics)
            pics += rle_rect(lit[k]["lit"])
        ents.append(struct.pack("<BBhhhhhhhhHI", zone, 1 if k in inmenu else 0, sx, sy, sw, sh,
                                x0, y0, x1 - x0, y1 - y0, 0, off))
    return struct.pack("<I", len(names) + len(extra)) + b"".join(ents) + pics


def panel_block(p, base):
    """PERFORM tabs + pads (ve.c it_t): u32 n, n x 32 B, s16 pad row x0 y0 x1 y1,
    then the pictures"""
    its = [r for r in p.rec if r["kind"] == "item"]
    if not its:
        return b""
    assert len(its) <= 80, "too many pads for the engine (ve.c MAXIT)"
    area, top = next((r["box"], r["top"]) for r in p.rec if r["kind"] == "padrow")
    head = 4 + 32 * len(its) + 28
    meter = next((r["meter"] for r in p.rec if r.get("meter")), ([(0, 0, 0)] * 6, 0))      # BUILD UP: 4 colours, unlit, drop + style
    b, pics, seen = struct.pack("<I", len(its)), b"", {}
    for r in its:
        x0, y0, x1, y1 = r["box"]
        off = []
        for im in (r["pics"] + [None] * 3)[:3]:
            if im is None:
                off.append(0)
                continue
            q = rle_rect(im)
            if q not in seen:
                seen[q] = base + head + len(pics)
                pics += q
            off.append(seen[q])
        b += struct.pack("<4B8h3I", r["tab"], r["k"], r["idx"], 0, x0, y0, x1 - x0, y1 - y0, *r["stock"], *off)
    return b + struct.pack("<6h", *area, top, 0) + struct.pack("<8H", *(c565(c) for c in meter[0]), meter[1], 0) + pics


def misc_block(have, p, base=0):
    """controls / indicators the design leaves out keep their stock picture
    (u32 n, i16 x y w h); indicators the design moves (u32 n, stock rect,
    design rect)"""
    perf = any(r["kind"] == "item" for r in p.rec)      # PERFORM: the pads cover these
    keep = [S.CONTROLS[k][1] for k in S.CONTROLS if k not in have and k != "needle"
            and not (perf and k in ("memory", "call <", "call >"))]
    keep += [S.INDICATORS[k] for k in S.INDICATORS if k not in have]
    mv = [(S.INDICATORS[r["what"]], r["box"]) for r in p.rec if r["kind"] == "stock"]
    b = struct.pack("<I", len(keep)) + b"".join(struct.pack("<4h", *k) for k in keep)
    b += struct.pack("<I", len(mv))
    for (sx, sy, sw, sh), (x0, y0, x1, y1) in mv:
        b += struct.pack("<8h", sx, sy, sw, sh, x0, y0, x1 - x0, y1 - y0)
    # drop-down menu: u32 1, i16 icon x0 y0 x1 y1, i16 row x0 y0 x1 y1, u32 row picture offset
    m = [r for r in p.rec if r["kind"] == "menu"]
    if m:
        m = m[0]
        b += struct.pack("<I8hI", 1, *m["burger"], *m["panel"], base + len(b) + 24)
        b += rle_rect(m["img"])
    else:
        b += struct.pack("<I", 0)
    return b


# --------------------------------------------------------------- compile --
def compile_spec(spec):
    spec, img, p = record(spec)
    return build(img, p, S.controls_of(spec), S._rgb(spec["colors"]["bg"]))


def stock_meter(r):
    """a look's beat ruler drawn like the deck's own TYPE 1 meter (tools/phasemeter):
    8 beats in 211 px, the playhead in the middle, ticks up, bars across the line.
    XDJ_METER=stock (deck_session / looks_file --meter stock; the app's Look page)"""
    x0, y0, x1, y1 = r["box"]
    play = min(max(r["play"], x0 + 106), x1 - 106)
    line = y1 - 8 if r.get("down") else y0 + 7
    return dict(r, box=(play - 105, line - 6, play + 106, line + 7), line=line, play=play, step=26,
                down=False, stock=True)


def split_lines(recs):
    """two lines of text under each other may not wipe each other's edge: where
    their boxes overlap a little, the lower one starts where the upper one ends
    (2026-12-13: a new artist line cut the tail off the title's g)"""
    t = sorted((r for r in recs if r["kind"] == "text" and not r.get("item")), key=lambda r: r["box"][1])
    for i, a in enumerate(t):
        for b in t[i + 1:]:
            A, B = a["box"], b["box"]
            over = A[3] - B[1]
            if min(A[2], B[2]) > max(A[0], B[0]) and A[1] < B[1] and 0 < over <= (B[3] - B[1]) * .4 and A[3] < B[3]:
                b["box"] = (B[0], A[3], B[2], B[3])


INK = None                                         # tools/viewengine_textbox_test.py listens here


def ink_rows(gl):
    """(first, last + 1) row with ink of all these glyphs, from the baseline"""
    rows = [(g[4] + int(n[0]), g[4] + int(n[-1]) + 1) for g in gl if g[1] and g[2]
            for n in [np.nonzero(np.asarray(g[6]).reshape(g[2], g[1]).max(1))[0]] if len(n)]
    return (min(a for a, _ in rows), max(b for _, b in rows)) if rows else (0, 0)


def fit_boxes(texts):
    """texts: [rec, baseline y, ink top, ink end]. A line's box is what gets wiped
    before a new text: every letter must be inside, or specks of the last track's
    artist stay (studio, big-wave: 2026-12-29). Where the line above really comes
    that low, this one moves down by those 1-2 pixels. -> the new baselines"""
    t = sorted((q for q in texts if not q[0].get("item")), key=lambda q: q[2])
    for i, q in enumerate(t):
        x0, y0, x1, y1 = q[0]["box"]
        for a in t[:i]:
            A = a[0]["box"]
            if min(A[2], x1) > max(A[0], x0) and A[1] < y0 and 0 < a[3] - q[2] <= 2:
                d = a[3] - q[2]
                q[1] += d; q[2] += d; q[3] += d
        if 0 < y0 - q[2] <= 3:
            for a in t[:i]:                       # the upper box gives those rows away (no ink of its own there)
                A = a[0]["box"]
                if min(A[2], x1) > max(A[0], x0) and A[1] < y0 and q[2] < A[3] <= y0:
                    a[0]["box"] = (A[0], A[1], A[2], max(a[3], q[2]))
            y0 = q[2]
        q[0]["box"] = (x0, y0, x1, max(y1, q[3]) if q[3] - y1 <= 3 else y1)
    return {id(q[0]): q[1] for q in texts}


def build(img, p, have, bgrgb, accent=(240, 120, 30), page=None):
    """the blob from a still picture `img` (live parts left out), the
    painter `p` (fonts for the glyphs, p.rec = the live parts, p.c =
    colours) and `have` = {deck control: its rect on this screen}"""
    img_q = S.V.theme(img, "stock") if S.V.DECK else img
    if DAY:
        img_q = day_img(img_q)
    atlases, akey = [], {}
    fields = []
    wave = ov = None
    split_lines(p.rec)
    for rec in p.rec:
        k = rec["kind"]
        if WCOL and k in ("waveform", "overview"):
            rec = dict(rec, c=dict(rec.get("c") or p.c, low=WCOL[0], mid=WCOL[1], high=WCOL[2]), pcols=None)
        if k == "waveform":
            wave = rec
            continue
        if k == "overview":
            ov = rec
            continue
        if k == "bar":
            fields.append(("bar", rec))
            continue
        if k in ("button", "stock", "menu", "item", "padrow"):
            continue
        if k == "dots":
            fields.append(("dots", rec))
            continue
        if k == "cover":
            fields.append(("cover", rec))
            continue
        if k == "ruler":
            fields.append(("ruler", stock_meter(rec) if os.environ.get("XDJ_METER") == "stock" else rec))
            continue
        if k == "patch":
            continue
        segs = []
        for src, size, weight, col, wcol in rec["segs"]:
            tab = src in NUMERIC
            key = (size, weight, tab)
            if key not in akey:
                akey[key] = len(atlases)
                atlases.append([size, weight, tab, set()])
            atlases[akey[key]][3] |= set(CHARSET[src])
            segs.append((SRC[src], akey[key], c565(col), c565(wcol) if wcol else 0xFFFF))
        fields.append(("text", rec, segs))
    # last: they paint over what the rulers put back (UTILITY > VINYL MIXING MODE); one
    # inside another (a label in its frame) goes with that one
    pat = [rec for rec in p.rec if rec["kind"] == "patch"]
    within = lambda a, b: a[0] >= b[0] and a[1] >= b[1] and a[2] <= b[2] and a[3] <= b[3]      # noqa: E731
    fields += [("patch", rec) for i, rec in enumerate(pat)
               if not any(within(rec["box"], q["box"]) and (rec["box"] != q["box"] or j < i)
                          for j, q in enumerate(pat) if j != i)]
    assert len(fields) <= 64, "too many live parts for the engine (ve.c lay_last)"
    # atlas bytes
    abin = []
    metrics, inks = [], []
    for size, weight, tab, chars in atlases:
        asc, desc, tabadv, gl = glyphs(p, size, weight, chars, tab)
        metrics.append((asc, desc))
        inks.append(ink_rows(gl))
        abin.append(pack_atlas(asc, desc, tabadv, gl))
    fbin = b""
    tx = []
    for f in fields:
        if f[0] == "text":
            rec, segs = f[1], f[2]
            y = rec["xy"][1]
            if rec["anchor"][1] == "m":            # middle -> baseline
                asc, desc = metrics[segs[0][1]]
                y = y + (asc - desc) / 2
            y = int(round(y))
            tx.append([rec, y, y + min(inks[g[1]][0] for g in segs), y + max(inks[g[1]][1] for g in segs)])
    base = fit_boxes(tx)
    # a thin progress line right under a number: the number's box must not wipe it
    # (studio: gone until the line next grew, 2026-12-29)
    for f in fields:
        if f[0] != "bar":
            continue
        for rec, _y, top, end in tx:
            x0, y0, x1, y1 = rec["box"]
            if min(x1, f[1]["x1"]) > max(x0, f[1]["x0"]) and y0 < f[1]["y0"] < y1 and end <= f[1]["y0"]:
                rec["box"] = (x0, y0, x1, f[1]["y0"])
    for f in fields:
        if f[0] == "text":
            rec, segs = f[1], f[2]
            x, y = rec["xy"][0], base[id(rec)]
            ax = rec["anchor"][0]
            bx = rec["box"]
            if INK is not None:
                INK.append((segs[0][0], bx, y + min(inks[g[1]][0] for g in segs), y + max(inks[g[1]][1] for g in segs)))
            s3 = (segs + [(0, 0, 0, 0)] * 3)[:3]
            fbin += struct.pack("<BBBBhhhhhh", 1, ord(ax), len(segs), rec.get("item", 0), int(round(x)), int(round(y)),
                                *[int(v) for v in bx])
            for src, ai, col, wcol in s3:
                fbin += struct.pack("<BBHH", src, ai, col, wcol)
            fbin += b"\0\0"
        elif f[0] == "bar":
            r = f[1]
            fbin += struct.pack("<BBBBhhhhhh", 2, 0, 0, 0, 0, 0, r["x0"], r["y0"], r["x1"], r["y1"] + 1)
            fbin += struct.pack("<BBHH", 0, 0, c565(r["back"]), c565(r["on"]))
            fbin += struct.pack("<BBHH", 0, 0, c565(r["warn"]), 0)
            fbin += b"\0" * 8
        elif f[0] == "cover":                      # the loaded track's cover (kind 5)
            fbin += struct.pack("<BBBBhhhhhh", 5, 0, 0, 0, 0, 0, *f[1]["box"]) + b"\0" * 20
        elif f[0] == "patch":                      # part of the still picture that VINYL MIXING MODE paints over (kind 6)
            fbin += struct.pack("<BBBBhhhhhh", 6, 0, 0, 0, 0, 0, *f[1]["box"])
            fbin += struct.pack("<BBHH", 0, 0, c565(f[1]["c"]), 0) + b"\0" * 14
        elif f[0] == "ruler":                      # live beat ruler (kind 4)
            r = f[1]
            x0, y0, x1, y1 = r["box"]
            fbin += struct.pack("<BBBBhhhhhh", 4, (1 if r.get("down") else 0) | (2 if r.get("stock") else 0), 1 if r.get("master") else 0, 0, r["play"], r["line"],
                                x0, y0, x1, y1)
            fbin += struct.pack("<BBHH", 0, 0, c565(r["c"]), c565(r["tick"]))
            fbin += struct.pack("<BBHH", 0, 0, c565(r["bar"]), r["step"])
            fbin += b"\0" * 8
        else:
            r = f[1]
            fbin += struct.pack("<BBBBhhhhhh", 3, 0, 0, 0, r["x"], r["y"], r["r"], r["n"], r["step"], r.get("hh", 0))
            fbin += struct.pack("<BBHH", 0, 0, c565(r["on"]), c565(r["off"]))
            fbin += struct.pack("<BBHH", 0, 0, c565(r["line"]), 0)
            fbin += b"\0" * 8
        assert len(fbin) % 36 == 0, len(fbin)
    bg = rle(img_q)
    HDR = 4 * 14
    off = HDR
    bg_off = off
    off += len(bg)
    field_off = off
    off += len(fbin)
    atlas_off = off
    atab = b""
    bits_all = b""
    bits_base = atlas_off + len(abin) * (8 + 96 * 8)
    for head, body, packed in abin:
        head = struct.pack("<I", bits_base + len(bits_all)) + head[4:]
        atab += head + body
        bits_all += packed + b"\0" * (-len(packed) % 4)
    off = bits_base + len(bits_all)
    wave_off = off
    geo = wave_block(wave, (wave or {}).get("c") or p.c) + ov_block(ov, (ov or {}).get("c") or p.c)
    ctl_off = off + len(geo)
    ctl = controls_block(have, p, ctl_off)
    misc_off = ctl_off + len(ctl)
    misc = misc_block(have, p, misc_off)
    misc += b"\0" * (-len(misc) % 4)
    pan_off = misc_off + len(misc)
    pan = panel_block(p, pan_off)
    pan += b"\0" * (-len(pan) % 4)
    pg_off = pan_off + len(pan)                 # menu pages: the content box + its colours
    pg = struct.pack("<4h8H", *page[0], *[c565(c) for c in page[1]], 0) if page else b""
    total = pg_off + len(pg)
    if True:                                    # the accent word as designed: the engine keeps the
        acc565 = _c565_raw(accent)              # deck's blue waveform for the 3000 / 1500X orange
    hdr = struct.pack("<4s13I", b"VE01", pg_off if page else 1, total, bg_off, len(fields), field_off, len(abin),
                      atlas_off, wave_off, wave_off + 48, c565(bgrgb) | acc565 << 16, ctl_off, misc_off,
                      pan_off if pan else 0)
    blob = hdr[:HDR] + bg + fbin + atab + bits_all + geo + ctl + misc + pan + pg
    assert len(blob) == total, (len(blob), total)
    return blob, img_q


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    src, out = a[0], a[1]
    spec = json.load(open(src)) if os.path.isfile(src) else S.PRESETS[src]
    blob, img = compile_spec(spec)
    open(out, "wb").write(blob)
    if "--png" in a:
        img.save(a[a.index("--png") + 1])
    print(f"{out}: {len(blob)} bytes")


if __name__ == "__main__":
    main()
