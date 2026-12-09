#!/usr/bin/env python3
"""mkscreen.py -- turn a view mock-up into the static picture the deck module
(tools/viewshot) blits: 256-colour palette + byte RLE, as build objects.

  .venv/bin/python tools/viewshot/mkscreen.py --view 1500x [--theme NAME]
                                             [--track ANLZ_DIR] [--out DIR]

Writes, in --out (default build/viewshot):
  vs_pal.bin    256 x RGB565 little endian
  vs_rle.bin    runs: (u8 n, u8 idx); n == 0 -> next u16 = count, then idx
  vs_image.S    .incbin wrapper with the _vs_pal / _vs_rle symbols
  meta.json     view, track, theme, sizes (the apply tool prints it)
  preview.png   exactly what the deck will show (quantised to 565)
"""
import argparse
import json
import os
import struct
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.dirname(HERE), ROOT]
import view_mockup as V                  # noqa: E402

W, H = V.W, V.H
OUT = os.path.join(ROOT, "build", "viewshot")


def track(dirname):
    w7, w6, beats, cues, path = V.load(dirname)
    V.set_track(w7, w6)
    base = os.path.splitext(os.path.basename(path or "track"))[0]
    artist, _, title = base.partition(" - ")
    title = title or base
    if "(Avi" in title and not title.endswith(")"):
        title = title.replace("(Avi", "(Avicii Edit)")
    bpm = beats[0][1] / 100.0 if beats else 0.0
    lo = np.convolve(w7[:, 2], np.ones(1200) / 1200, "valid")
    pos = float(np.argmax(lo)) / 150.0 + 1.0
    return w7, w6, beats, cues, title, artist, pos, bpm


def runs(idx):
    """Background (index 255) runs get 1-byte tokens, colours 2 bytes:
        0x00 + u16 = long background      0x01..0x7f = background 1..127
        0x80 + u16 + idx = long colour    0x81..0xff = colour 1..127"""
    flat = idx.ravel()
    starts = np.r_[0, np.flatnonzero(flat[1:] != flat[:-1]) + 1]
    ends = np.r_[starts[1:], flat.size]
    out = bytearray()
    for s, e in zip(starts.tolist(), ends.tolist()):
        n, v = e - s, int(flat[s])
        bg = v == 255
        while n:
            if n <= 127:
                if bg:
                    out.append(n)
                else:
                    out += bytes((128 + n, v))
                n = 0
            else:
                k = min(n, 65535)
                out += (b"\x00" if bg else b"\x80") + struct.pack("<H", k)
                if not bg:
                    out += bytes((v,))
                n -= k
    return bytes(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--view", default="1500x", choices=("3000", "1500x"))
    ap.add_argument("--theme", default="stock")
    ap.add_argument("--track", default=V.DEF_DIR)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    w7, w6, beats, cues, title, artist, pos, bpm = track(a.track)
    img = V.render(a.view, w7, w6, beats, cues, title, artist, pos, bpm, "A",
                   a.theme, ph=V.phrases(a.track))
    q = img.quantize(colors=256, method=Image.MEDIANCUT, dither=Image.NONE)
    idx = np.asarray(q, np.uint8)
    pal8 = np.asarray(q.getpalette()[:768], np.uint8).reshape(-1, 3).astype(np.uint16)
    # background (the most common colour) must sit at index 255: the RLE
    # spends one byte, not two, on it
    vals, cnts = np.unique(idx, return_counts=True)
    bg = int(vals[np.argmax(cnts)])
    if bg != 255:
        rem = idx.copy()
        rem[idx == bg] = 255
        rem[idx == 255] = bg
        idx = rem
        p = pal8.copy()
        pal8[bg], pal8[255] = p[255], p[bg]
    pal565 = ((pal8[:, 0] >> 3) << 11) | ((pal8[:, 1] >> 2) << 5) | (pal8[:, 2] >> 3)
    rle = runs(idx)

    os.makedirs(a.out, exist_ok=True)
    open(os.path.join(a.out, "vs_pal.bin"), "wb").write(
        pal565.astype("<u2").tobytes())
    open(os.path.join(a.out, "vs_rle.bin"), "wb").write(rle)
    pal_abs = os.path.abspath(os.path.join(a.out, "vs_pal.bin"))
    rle_abs = os.path.abspath(os.path.join(a.out, "vs_rle.bin"))
    open(os.path.join(a.out, "vs_image.S"), "w").write(
        "        .section .rodata\n"
        "        .global _vs_pal\n"
        "        .align 2\n"
        "_vs_pal:\n"
        f'        .incbin "{pal_abs}"\n'
        "        .global _vs_rle\n"
        "_vs_rle:\n"
        f'        .incbin "{rle_abs}"\n'
        "        .global _vs_rle_end\n"
        "_vs_rle_end:\n")

    # what the panel will actually show (palette -> RGB888, 565 reconstruction)
    p = pal565
    rec = np.stack([((p >> 11) & 31) * 255 // 31, ((p >> 5) & 63) * 255 // 63,
                    (p & 31) * 255 // 31], axis=-1).astype(np.uint8)
    Image.fromarray(rec[idx]).save(os.path.join(a.out, "preview.png"))

    meta = {"view": a.view, "theme": a.theme, "track": a.track, "bg": 255,
            "title": f"{artist} - {title}" if artist else title,
            "bpm": round(bpm, 1), "pos": round(pos, 2),
            "w": W, "h": H, "colors": 256,
            "rle_bytes": len(rle), "palette_bytes": pal565.nbytes}
    open(os.path.join(a.out, "meta.json"), "w").write(json.dumps(meta, indent=1))
    print(f"{a.view}/{a.theme}: {len(rle):,} B RLE + {pal565.nbytes} B palette "
          f"({meta['title']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
