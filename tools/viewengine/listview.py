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
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
from PIL import Image, ImageDraw          # noqa: E402
import compile as C                       # noqa: E402
import screen_spec as S                   # noqa: E402
import cdjview as J                       # noqa: E402
import viewstyles as VS                   # noqa: E402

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


def compile_list(view):
    view, day = C.day_of(view)
    if day:
        with C.day_on(True):
            return compile_list(view)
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
    return C.build(R.img, p, R.have, bgc, st.ACC, page=(BOX, col))


if __name__ == "__main__":
    b, im = compile_list(sys.argv[1])
    im.save(sys.argv[2])
    print(sys.argv[1], len(b), "bytes")
