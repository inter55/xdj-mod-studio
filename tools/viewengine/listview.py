#!/usr/bin/env python3
"""listview.py -- the MENU PAGES of every look: BROWSE, TAG LIST, INFO, UTILITY,
SEARCH (and the MENU pop-up over the player). Our frame -- top bar, source
buttons, player strip, overview -- around the deck's own content box, which
keeps working as stock; the engine (ve.c, "menu pages") turns the box's big
pictures into flat colours of the look. Built from each look's PERFORM
screen: same top bar and lower part, the pads make room for the box.

    .venv/bin/python tools/viewengine/listview.py LOOK OUT.png
"""
import sys
import os
import struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
from PIL import Image, ImageDraw          # noqa: E402
import compile as C                       # noqa: E402
import screen_spec as S                   # noqa: E402
import cdjview as J                       # noqa: E402
import viewstyles as VS                   # noqa: E402

ROOM = 0x20000                            # viewengine_apply.ROOM8
BOX = (98, 76, 788, 319)                  # the deck's content box
NAV = ("browse", "tag list", "info", "menu", "perform")
SIDE = (("rekordbox", "REKORDBOX"), ("link", "LINK"), ("usb", "USB"), ("vinyl brake", "VINYL BRAKE"))


def _lum(c):
    return (c[0] * 3 + c[1] * 6 + c[2]) / 10


def skin(view):
    """(drawing helper, recorded PERFORM screen)"""
    if isinstance(view, str) and view in ("3000", "1500x"):
        st = J.Skin3000() if view == "3000" else J.Skin()
        st.F = lambda z, w=500: J.V.ui_font(z, w)
        return st, (J.build_3000 if view == "3000" else J.build_1500x)(True)
    st = VS.STYLES[view]() if isinstance(view, str) and view in VS.STYLES else \
        VS.SpecStyle(S.PRESETS[view] if isinstance(view, str) else view)
    return st, st.perform()


def colours(view, st):
    """box colours: bg, row line, title bar, cursor, ink on it, text, pop-up"""
    m = S._mix
    if view == "1500x":
        return (16, 17, 20), (44, 46, 52), (34, 36, 42), (30, 110, 235), (255, 255, 255), (255, 255, 255), (44, 48, 56)
    if view == "3000":
        return (8, 8, 10), (52, 54, 60), (41, 40, 49), (224, 226, 232), (0, 0, 0), (255, 255, 255), (48, 47, 57)
    base = getattr(st, "GL", st.BG)
    white = (255, 255, 255) if _lum(base) < 120 else (0, 0, 0)
    bg = m(base, white, .04)
    cur = st.ACC
    ink = (0, 0, 0) if _lum(cur) > 110 else (255, 255, 255)
    return bg, m(base, white, .18), m(base, white, .13), cur, ink, white, m(base, white, .12)


def build(view):
    st, R = skin(view)
    img, d = R.img, R.d
    top = st.TOP
    ov = min([r["box"][1] for r in R.rec if r["kind"] in ("text", "button", "overview") and "item" not in r
              and r["box"][1] >= 316] + [338])
    y1 = min(332, ov - 1)                       # where the look's lower part starts
    # ---- the top bar's drop-down goes: its buttons are down the side here
    menu = next((r for r in R.rec if r["kind"] == "menu"), None)
    keep = []
    for r in R.rec:
        k = r["kind"]
        if k in ("item", "padrow", "waveform", "ruler", "menu") or r.get("item") or r.get("tab"):
            continue
        if k == "button" and (menu and r["which"] in menu["items"]):
            continue
        b = r.get("box")
        if b and k != "cover" and b[1] >= top - 4 and b[1] < y1:
            continue
        if k == "dots":
            continue
        keep.append(r)
    R.rec[:] = keep
    if menu:
        b = menu["burger"]
        R.d.rectangle((b[0] + 2, 8, min(b[2], 797), min(top, b[3]) - 5), fill=img.getpixel((b[0] + 1, 10)))
    bgc = img.getpixel((0, top + 2)) if view == "retro" else st.BG
    d.rectangle((0, top, 799, y1), fill=bgc)
    for k in ("memory", "call <", "call >"):
        R.have.pop(k, None)
    # ---- the open page's key is underlined
    for k in NAV:
        r = tuple(int(v) for v in R.have[k])
        lit = img.crop((r[0], r[1], r[2] + 1, r[3] + 1))
        h = r[3] - r[1]
        ImageDraw.Draw(lit).rectangle((3, h - 4, r[2] - r[0] - 3, h - 1), fill=st.ACC if view != "1500x" else (30, 110, 235))
        R.rec.append({"kind": "button", "which": k, "box": r, "lit": lit})
    # ---- sources + VINYL BRAKE down the side
    n, gap = len(SIDE), 6
    ht = (BOX[3] - BOX[1] - (n - 1) * gap) / n
    for i, (k, lab) in enumerate(SIDE):
        yy = BOX[1] + i * (ht + gap)
        r = (6, int(yy), 90, int(yy + ht) - 1)

        def f(dd, q, lit, lab=lab):
            st.tab(dd, q, 1 if lit else 0)
            ink = st.TABINK if lit else getattr(st, "PLASTIC", st.WHITE)
            ln = lab.split(" ")
            for j, s in enumerate(ln):
                st.text(dd, ((q[0] + q[2]) / 2, (q[1] + q[3]) / 2 + (j - (len(ln) - 1) / 2) * 15), s, st.F(12, 600), ink)
        R.have.pop(k, None)
        R.button(k, r, f)
    # ---- the beat, above the box
    col = colours(view, st)
    w = (BOX[2] - 6 - BOX[0] - 3 * 6) / 4
    yb = (top + BOX[1]) // 2
    R.rec.append({"kind": "dots", "x": int(BOX[0] + w / 2), "y": yb, "r": int(w / 2), "step": int(w + 6), "n": 4,
                  "hh": 3, "on": st.ACC, "off": S._mix(bgc, (255, 255, 255) if _lum(bgc) < 120 else (0, 0, 0), .16),
                  "line": (235, 60, 60)})
    d.rectangle(BOX, fill=col[0])
    return st, R, col, bgc


# ---- the on-screen keyboard (BROWSE > SEARCH, UTILITY > HISTORY NAME). Same
# places as the deck's own keys: its touch handling stays. (x of the first key,
# y, letters, numbers); the deck numbers a held key 1..26 = A..Z, on the number
# page in the order of NUMID; 0 = the page key, 27 SPACE, 28 delete.
KBY = 320
KROWS = ((40, 332, "QWERTYUIOP", "1234567890"), (73, 376, "ASDFGHJKL", "#+-/:()&@"), (106, 420, "ZXCVBNM", ".,?!'\"~"))
NUMID = "0123456789!?&@'()+,-./:~\"#"


def keyboard(st, bgc, plain=False):
    """bytes behind the page block (ve.c kb_draw): 2 x u32 picture offset (from
    here), u16 face, u16 held, 2 x 29 x s16 x0 y0 x1 y1, the two pictures.
    plain = flat keys with a thin edge: a third smaller"""
    import numpy as np
    pics, rects, face = [], b"", None
    ink = getattr(st, "PLASTIC", st.WHITE)
    for page in (0, 1):
        img = Image.new("RGB", (800, 160), bgc)
        dd = ImageDraw.Draw(img)
        at = {}

        def key(i, r, s=None, z=20):
            at[i] = r
            q = (r[0], r[1] - KBY, r[2], r[3] - KBY)
            st.tab(dd, q, 0)
            f = _face(img, q)
            if plain or sum(abs(a - b) for a, b in zip(f, bgc)) < 24:
                dd.rectangle(q, fill=f, outline=S._mix(f, ink, .3))
            cx, cy = (q[0] + q[2] + 1) / 2, (q[1] + q[3] + 1) / 2
            if s:
                st.text(dd, (cx, cy), s, st.F(z, 500), ink)
            else:                                        # delete
                dd.polygon([(cx - 17, cy), (cx - 8, cy - 9), (cx + 16, cy - 9), (cx + 16, cy + 9), (cx - 8, cy + 9)], fill=ink)
                for w in (0, 1):
                    dd.line((cx - 2 + w, cy - 4, cx + 6 + w, cy + 4), fill=f)
                    dd.line((cx - 2 + w, cy + 4, cx + 6 + w, cy - 4), fill=f)
        for x, y, *chars in KROWS:
            for i, ch in enumerate(chars[page]):
                n = NUMID.index(ch) + 1 if page else ord(ch) - 64
                key(n, (x + 66 * i, y, x + 66 * i + 59, y + 35), ch)
        key(0, (18, 420, 82, 455), "ABC" if page else "123", 15)
        key(27, (693, 420, 781, 455), "SPACE", 13)
        key(28, (717, 332, 781, 367))
        assert sorted(at) == list(range(29))
        face = _face(img, (at[1][0], at[1][1] - KBY, at[1][2], at[1][3] - KBY))
        rects += b"".join(struct.pack("<4h", at[i][0], at[i][1], at[i][2] + 1, at[i][3] + 1) for i in range(29))
        pics.append(C.day_img(img) if C.DAY else img)
    held = S._mix(face, ink, .4)
    out, off = b"", 12 + len(rects)
    head = b""
    for im in pics:
        a = np.asarray(im.convert("RGB")).astype(np.uint32)
        px = (a[..., 0] >> 3) << 11 | (a[..., 1] >> 2) << 5 | a[..., 2] >> 3
        rows, tab, same = b"", [], {}
        for r in px:
            cut = np.flatnonzero(np.diff(r)) + 1
            e = b"".join(struct.pack("<HH", n, int(r[x])) for x, n in zip([0, *cut], np.diff([0, *cut, 800])))
            if e not in same:
                same[e] = 4 + 4 * 160 + len(rows)
                rows += e
            tab.append(same[e])
        head += struct.pack("<I", off + len(out))
        out += struct.pack("<HH160I", 800, 160, *tab) + rows
    return head + struct.pack("<HH", C.c565(face), C.c565(held)) + rects + out


def _face(img, q):
    """the colour most of a key has"""
    n, c = max(img.crop((q[0], q[1], q[2] + 1, q[3] + 1)).getcolors(9999))
    return c


def compile_list(view):
    view, day = C.day_of(view)
    if day:
        with C.day_on(True):
            return compile_list(view)
    view = C.wave_of(view)[0]                           # (no waveform on these pages)
    st, R, col, bgc = build(view)
    if isinstance(st, VS.Style):
        p = st.p
        if type(st).F is not VS.Style.F:
            p.F = st.F
    else:
        p = S.Painter(S.clean({"name": "cdj-" + view, "font": "spartan", "radius": 4, "caps": True, "colors": {"bg": "#000000"},
                               "items": [{"type": "panel", "x": 0, "y": 0, "w": 8, "h": 8}]}), R.img)
    p.rec = R.rec
    missing = [k for k in list(S.CONTROLS) + list(S.INDICATORS) if k not in R.have and k not in ("memory", "call <", "call >")]
    assert not missing, (view, missing)
    b, img = C.build(R.img, p, R.have, bgc, st.ACC, page=(BOX, col))
    kb = keyboard(st, bgc)
    if len(b) + len(kb) > ROOM:
        kb = keyboard(st, bgc, True)
    if len(b) + len(kb) > ROOM:                         # an own design with no room left: the deck's own keyboard
        return b, img
    pg = struct.unpack_from("<I", b, 4)[0]
    assert pg + 24 == len(b)
    b = b[:8] + struct.pack("<I", len(b) + len(kb)) + b[12:pg + 22] + struct.pack("<H", 24) + kb
    return b, img


if __name__ == "__main__":
    b, im = compile_list(sys.argv[1])
    im.save(sys.argv[2])
    print(sys.argv[1], len(b), "bytes")
