"""pagepic.py -- what a look's PERFORM screen and menu pages will look like,
drawn from the same records the deck's data is made of (for the app's preview;
the real pictures of the built-in looks come from the emulated deck)."""
import os
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [p for p in (HERE, os.path.dirname(HERE)) if p not in sys.path]
import numpy as np                        # noqa: E402
from PIL import ImageDraw                 # noqa: E402
import listview                           # noqa: E402
VAL = {"title": "Midnight Drive", "artist": "The Examples", "len": "05:22", "bpm": "128", "bpm2": ".0", "key": "F#m",
       "player": "1", "trackno": "01", "loop": "", "time": "03:50", "time2": "03:50", "ms3": ".212", "tempo": "+0.00",
       "lit%": "%", "range": "±10", "mt": "MT", "peer": "2", "peerbpm": "128.0", "cuebars": "04.1", "cuetime": "0:07", "cl0": "A", "cl1": "B",
       "cl2": "C", "ct0": "00:30", "ct1": "01:32", "ct2": "02:40", "cpage": "A-C", "clock": "20:50"}
ROWS = (("ARTIST", "Adventure"), ("ALBUM", "After Hours"), ("TRACK", "City Lights"), ("KEY", "Midnight Drive"),
        ("PLAYLIST", "Northbound"), ("HISTORY", "Slow Motion"), ("SEARCH", "Warehouse"))
POS = .28                                 # of the example track


def picture(view, screen, w7, w6):
    """screen: "perform" or "menus" """
    if screen == "perform":
        st, R = listview.skin(view)
    else:
        st, R, col, _bg = listview.build(view)
    img, d = R.img, R.d
    at = int(len(w7) * POS)
    for r in R.rec:
        k = r["kind"]
        if k == "item" and r["tab"] in (0, 1):
            lit = r["tab"] == 0 and r["idx"] == 1
            img.paste(r["pics"][1 if lit else 0], r["box"][:2])
        elif k == "dots":
            for i in range(r["n"]):
                x = r["x"] + i * r["step"]
                d.rectangle((x - r["r"], r["y"] - r.get("hh", r["r"]), x + r["r"], r["y"] + r.get("hh", r["r"])),
                            fill=r["on"] if i == 1 else r["off"])
        elif k == "ruler":
            x0, _y0, x1, _y1 = r["box"]
            d.line((x0, r["line"], x1, r["line"]), fill=r["c"], width=2)
            for n, x in enumerate(range(x0 + (r["play"] - x0) % r["step"], x1, r["step"])):
                up = r["line"] + (6 if r["down"] else -6)
                d.line((x, r["line"], x, up), fill=r["bar"] if n % 4 == 1 else r["tick"])
        elif k in ("waveform", "overview"):
            x0, y0, x1, y1 = r["box"]
            n, c = x1 - x0, r["c"]
            if k == "waveform":
                px = int(n * r["playhead"])
                src = w7[np.clip(at + (np.arange(n) - px) * 2, 0, len(w7) - 1)].astype(float)
                top = np.percentile(w7.astype(float) @ (.4, .3, 1), 99)
            else:
                px = int(n * POS)
                src = w6[np.arange(n) * len(w6) // n].astype(float)
                top = np.percentile(w6.astype(float) @ (.72, .26, 1), 98)
            mid, high, low = src[:, 0], src[:, 1], src[:, 2]
            h = (y1 - y0) // 2 if k == "waveform" else y1 - y0 - 8
            for x in range(n):
                a = low[x] / top * h * .95
                b, e = a + mid[x] * .4 / top * h, 0
                e = b + high[x] * .3 / top * h
                for v, q in ((e, "high"), (b, "mid"), (a, "low")):
                    v = int(min(v, h))
                    f = c[q] if x >= px or k == "waveform" else tuple((p + g) // 2 for p, g in zip(c[q], c["bg"]))
                    if k == "waveform":
                        d.line((x0 + x, y0 + h - v, x0 + x, y0 + h + v), fill=f)
                    elif v:
                        d.line((x0 + x, y1 - v, x0 + x, y1), fill=f)
            d.line((x0 + px, y0, x0 + px, y1), fill=c.get("head", c.get("high")), width=2)
    for r in R.rec:
        if r["kind"] != "text" or r.get("item", 0) > 10:
            continue
        seg = [(VAL.get(s, ""), st.F(z, w), c) for s, z, w, c, _ in r["segs"]]
        dot = hasattr(seg[0][1], "glyph")
        ln = [f.getlength(s) if not dot else sum(f.glyph(ch)[4] for ch in s if ch in listview.VS.DOT) for s, f, _c in seg]
        x, y = r["xy"]
        a = r["anchor"]
        x -= sum(ln) * {"l": 0, "m": .5, "r": 1, "p": 0}[a[0]]
        if a[0] == "p":                                  # the decimal point stays where it is
            x -= ln[0]
        for (s, f, c), w in zip(seg, ln):
            if s:
                st.text(d, (x, y), s, f, c, "l" + a[1])
            x += w
    if screen != "perform":
        x0, y0, x1, y1 = listview.BOX
        bg, sep, head, cur, curink, ink, _pop = col
        f = st.F(22, 500) if view != "retro" else listview.VS.DotFont(2)
        st_text = lambda xy, t, c: st.text(d, (xy[0], xy[1] + 8), t, f, c, "ls")     # noqa: E731
        d.rectangle((x0, y0, x1, y0 + 27), fill=head)
        st_text((x0 + 14, y0 + 14), "USB", ink)
        for i, (a, b) in enumerate(ROWS):
            y = 106 + 30 * i
            d.line((110, y + 29, 782, y + 29), fill=sep)
            if i == 2:
                d.rectangle((110, y, 508, y + 28), fill=cur)
            st_text((114, y + 14), a, curink if i == 2 else ink)
            st_text((530, y + 14), b, ink)
    return img


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
    from studio import community as CM
    import json
    v = sys.argv[1]
    w7, w6, _b = CM._demo_track()
    picture(json.load(open(v)) if v.endswith(".json") else v, sys.argv[2], w7, w6).save(sys.argv[3])
