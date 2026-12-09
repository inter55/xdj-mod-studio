#!/usr/bin/env python3
"""view_mockup_light.py -- light-mode versions of the view mock-ups, like the
CDJ-1500X's LIGHT appearance (AlphaTheta product shot): white chrome, warm
beige buttons, dark text, coloured buttons keep white text, waveforms stay on
black. Works on the rendered stock PNGs (post-process, mock-up only).

  .venv/bin/python tools/view_mockup_light.py
  -> screenshots/view_mockup/*_light.png + compare_light.png
"""
import glob
import os

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "screenshots/view_mockup")

# areas that stay dark (waveforms), per screen kind; y ranges at 800x480
DARK = {"3000": {"main": (64, 300), "perform": (64, 226)},
        "1500x": {"main": (54, 340), "perform": (54, 270)}}


def box(a, r):
    """mean over a (2r+1)^2 window"""
    k = 2 * r + 1
    p = np.pad(a, r, mode="edge").cumsum(0).cumsum(1)
    p = np.pad(p, ((1, 0), (1, 0)))
    return (p[k:, k:] - p[:-k, k:] - p[k:, :-k] + p[:-k, :-k]) / (k * k)


def light(img, keep=None):
    a = np.asarray(img.convert("RGB")).astype(np.float32) / 255.0
    mx, mn = a.max(2), a.min(2)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
    l = (mx + mn) / 2
    colour = (sat > 0.35) & (mx > 0.25)
    near = box(colour.astype(np.float32), 4) > 0.45      # text sitting on a coloured button
    neutral = ~colour & ~near
    # neutrals: dark backgrounds -> near white, light text -> dark ink
    nl = np.where(l < 0.5, 1.0 - 0.9 * l, (1.0 - l) ** 1.6 * 0.9)
    # mid greys (buttons, panels) get the 1500X beige
    mid = np.clip(1.0 - np.abs(nl - 0.82) / 0.12, 0, 1)[..., None]
    warm = np.array([1.0, 0.965, 0.90], np.float32)
    out = np.where(neutral[..., None], nl[..., None] * (1 - mid + mid * warm), a)
    # coloured pixels: a touch darker so they read on white
    out = np.where(colour[..., None], a * 0.92, out)
    if keep:
        y0, y1 = keep
        out[y0:y1] = a[y0:y1]
    return Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8))


def kind(name):
    if "perform" in name or "touchfx" in name:
        return "perform"
    if any(k in name for k in ("utility", "shortcut", "trackfilter")):
        return None
    return "main"


def main():
    done = []
    for p in sorted(glob.glob(os.path.join(D, "*_stock.png"))):
        name = os.path.basename(p)
        if name.startswith("compare") or "_2x" in name:
            continue
        view = name.split("_")[0]
        if view not in DARK:
            continue
        k = kind(name)
        keep = DARK[view][k] if k else None
        if "touchfx" in name:
            keep = None
        out = p.replace("_stock.png", "_light.png")
        light(Image.open(p), keep).save(out)
        done.append(out)
        print(out)
    pick = [f"{v}_{n}_light.png" for n in ("stock", "perform_hotcue", "utility",
                                             "shortcut", "trackfilter_bpmkey", "touchfx")
            for v in ("3000", "1500x")]
    pick = [os.path.join(D, x.replace("_stock_light", "_light")) for x in pick]
    pick = [x for x in pick if os.path.exists(x)]
    ims = [Image.open(x) for x in pick]
    rows = (len(ims) + 1) // 2
    sheet = Image.new("RGB", (1610, rows * 490 - 10), (40, 40, 40))
    for i, im in enumerate(ims):
        sheet.paste(im.resize((800, 480)), ((i % 2) * 810, (i // 2) * 490))
    sheet.save(os.path.join(D, "compare_light.png"))


if __name__ == "__main__":
    main()
