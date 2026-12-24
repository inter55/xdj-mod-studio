#!/usr/bin/env python3
"""lookfont.py -- each look's own letters for the deck's lists (tools/lookfont/
lf.c): rendered here from the look's open-licensed font, 27-px cell, 4 levels.

    .venv/bin/python tools/viewengine/lookfont.py LOOK      size of the data
"""
import os
import struct
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import numpy as np                        # noqa: E402
from PIL import Image, ImageDraw          # noqa: E402

BASE, DATA, ROOM = 0x09A2C000, 0x09A2D000, 0xF000
CELL, BL = 27, 19                         # cell height, baseline row
PAGES = ("cp1252", "cp1250", "cp1254")    # the engine's charsets 4, 5, 8


def glyph(f, ch):
    """(advance, first row, 2-bit levels) or None: not in this font"""
    if hasattr(f, "glyph"):                             # retro's dot letters
        from viewstyles import DOT
        if ch not in DOT:
            return None
        gw, gh, dx, dy, adv, a = f.glyph(ch)
        if not gw:
            return adv, 0, np.zeros((0, 0), np.uint8)
        return adv, BL + dy, np.asarray(a, np.uint8)
    adv = int(round(f.getlength(ch)))
    im = Image.new("L", (64, 64), 0)
    ImageDraw.Draw(im).text((16, 40), ch, font=f, fill=255, anchor="ls")
    a = np.asarray(im, np.float32)
    q = np.clip(np.round((a / 255) ** .8 * 3), 0, 3).astype(np.uint8)
    ys, xs = np.nonzero(q)
    if not len(ys):
        return adv, 0, np.zeros((0, 0), np.uint8)
    x0 = min(16, xs.min())
    lead = 16 - x0                                      # ink left of the origin: shift it in
    q = q[:, x0:]
    y0, y1 = max(ys.min(), 40 - BL), min(ys.max() + 1, 40 - BL + CELL)
    w = max(adv + lead, xs.max() + 1 - x0)
    return min(w, 28), int(y0 - 40 + BL), q[y0:y1, :min(w, 28)]


def build(view):
    import listview
    import compile as C
    view = C.wave_of(C.day_of(view)[0])[0]                            # day mode: same letters
    st = listview.skin(view)[0]
    if view == "retro":
        from viewstyles import DotFont
        f = DotFont(2)
    else:                                               # capitals 16-17 px tall, like the deck's
        z = 20
        while True:
            f = st.F(z, 500 if view != "minimal" else 400)
            if -f.getbbox("H", anchor="ls")[1] >= 16 or z > 30:
                break
            z += 1
    none = None if hasattr(f, "glyph") else bytes(f.getmask("\uffff"))      # the "letter missing" box
    recs, index, cache = b"", [], {}
    base = 4 + 3 * 512
    for pg in PAGES:
        for c in range(256):
            try:
                ch = bytes([c]).decode(pg)
            except UnicodeDecodeError:
                ch = ""
            if c < 32 or not ch or c == 127 or (none and ch not in " \xa0" and bytes(f.getmask(ch)) == none):
                index.append(0xFFFF)
                continue
            if ch not in cache:
                g = glyph(f, ch)
                if g is None:
                    cache[ch] = 0xFFFF
                else:
                    w, y0, a = g
                    h = a.shape[0]
                    rb = (a.shape[1] + 3) // 4 if h else 0
                    row = np.zeros((h, rb * 4), np.uint8)
                    if h:
                        row[:, :a.shape[1]] = a
                    b = (row[:, 0::4] << 6 | row[:, 1::4] << 4 | row[:, 2::4] << 2 | row[:, 3::4]).astype(np.uint8).tobytes() if h else b""
                    cache[ch] = (base + len(recs)) // 4
                    q = struct.pack("<4B", w, y0, h, rb) + b
                    recs += q + b"\0" * (-len(q) % 4)
            index.append(cache[ch])
    out = b"LFD1" + struct.pack("<768H", *index) + recs
    assert len(out) <= ROOM, (view, len(out))
    return out


if __name__ == "__main__":
    print(len(build(sys.argv[1])), "bytes")
