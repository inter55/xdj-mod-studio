#!/usr/bin/env python3
"""view_deck_test.py -- EMULATOR deck test for the CDJ-3000 / CDJ-1500X view
modes (docs/THEME_MODES.md).

The mock-ups draw 8-bit Mac PNGs; a deck screen is 800x480 RGB565 in two
768,000-byte framebuffers. This test draws each view from a REAL track's own
rekordbox analysis, writes it through the loaded deck snapshot's framebuffer
in the deck's format, reads it back the way the scan-out does, and checks:

  * the picture is exactly 800x480 and fits both buffers
  * it survives RGB565 (the panel's own limit; max 7/255 per channel)
  * every documented layout band has content (top bar, phase rows,
    waveform, info row, bottom row) -- a layout regression goes red
  * it really replaced the stock screen of a deck with a track loaded

PASS/FAIL per view; screenshots in screenshots/view_deck/.

WHY THE EMULATOR (and not the deck yet): a view mode is still a design
(docs/THEME_MODES.md "Order" step 2). Nothing in the firmware draws it, so
there is nothing to install on the player. This test is the gate a future
renderer (C, flush hook) must pass, and it fixes the frame geometry that
renderer has to fit. The REAL-deck checks left over are in
docs/THEME_MODES.md: full-repaint frame rate, panel gamma and touch zones.

  .venv/bin/python tools/view_deck_test.py [--view 3000|1500x|both]
                                          [--theme NAME] [--track ANLZ_DIR]
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, ROOT]
import view_mockup as V                  # noqa: E402
from emu.machine import Machine          # noqa: E402

W, H = V.W, V.H
FB_BYTES = W * H * 2                     # 768,000
FB0, FB1 = 0x0E780000, 0x0E83B800
LCD_BASE = 0xFE940430                    # 2DG: displayed framebuffer address
MODE = 0x0B6C4264                        # 3 = loaded/paused, 5 = playing
TITLE_TEXT = 0x09D30430                  # the title widget's UTF-16 text buffer

# layout bands measured from the reference screens (docs/THEME_MODES.md).
# Each must contain ink; an empty band means an element left its place.
BANDS = {
    "3000": (("top bar / tabs", 0, 60), ("phase rows", 76, 118),
             ("main waveform", 135, 285), ("info row", 322, 382),
             ("bottom row / overview", 386, 472)),
    "1500x": (("status bar / tabs", 0, 50), ("BACK + other deck", 56, 104),
              ("main waveform", 140, 320), ("info row", 345, 398),
              ("bottom row / overview", 398, 480)),
}


def rgb565(img):
    """8-bit RGB -> the deck's 16-bit words (little endian, as in RAM)"""
    a = np.asarray(img.convert("RGB"), np.uint16)
    v = ((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)
    return v.astype("<u2").tobytes()


def rgb888(buf):
    """what the panel shows for a framebuffer (same maths as fb_png)"""
    a = np.frombuffer(buf, dtype="<u2").astype(np.uint32)
    r, g, b = (a >> 11) & 0x1F, (a >> 5) & 0x3F, a & 0x1F
    return np.dstack([((r * 255 + 15) // 31), ((g * 255 + 31) // 63),
                      ((b * 255 + 15) // 31)]).astype(np.uint8).reshape(H, W, 3)


def deck_track(m):
    """(loaded?, what the deck's own title buffer says) -- this proves the
    snapshot is a deck with a track up, not an idle home screen"""
    b = bytes(m.mem.r_block(TITLE_TEXT, 0x80) or b"")
    s = b.decode("utf-16-le", "ignore").split("\x00")[0].strip()
    s = "".join(ch for ch in s if ch.isprintable())
    mode = m.mem.r32(MODE) & 0xFF
    return (mode in (3, 5) and len(s) >= 2), f"mode {mode}, title {s!r}"


def shown_index(m):
    reg = m.mem.dev.reg
    base = sum(reg.get(LCD_BASE + i, 0) << (8 * i) for i in range(4))
    return 1 if (base & 0x1FFFFFFF) == (FB1 & 0x1FFFFFFF) else 0


def track(dirname):
    """the same values the standalone mock-up uses, from the track itself"""
    w7, w6, beats, cues, path = V.load(dirname)
    V.set_track(w7, w6)
    base = os.path.splitext(os.path.basename(path or "track"))[0]
    artist, _, title = base.partition(" - ")
    title = title or base
    if "(Avi" in title and not title.endswith(")"):
        title = title.replace("(Avi", "(Avicii Edit)")
    bpm = beats[0][1] / 100.0 if beats else 0.0
    lo = np.convolve(w7[:, 2], np.ones(1200) / 1200, "valid")
    pos = float(np.argmax(lo)) / 150.0 + 1.0        # busiest 8 s of lows
    return w7, w6, beats, cues, title, artist, pos, bpm


def run_view(view, theme, dirname, m, outdir):
    w7, w6, beats, cues, title, artist, pos, bpm = track(dirname)
    other = None
    img = V.render(view, w7, w6, beats, cues, title, artist, pos, bpm, "A",
                   theme, ph=V.phrases(dirname), other=other)
    enc = rgb565(img)

    checks = []

    def check(name, ok, note=""):
        checks.append(bool(ok))
        print(("  ok   " if ok else "  FAIL ") + name
              + (("  (" + note + ")") if note else ""), flush=True)

    print(f"\n{view} / {theme}", flush=True)
    check("frame is 800x480", img.size == (W, H), f"{img.size[0]}x{img.size[1]}")
    check("one framebuffer is 768,000 bytes", len(enc) == FB_BYTES,
          f"{len(enc):,} B")
    loaded, why = deck_track(m)
    check("deck snapshot has a track loaded", loaded, why)

    idx = shown_index(m)
    stock = bytes(m.mem.fb[idx])                    # before the view
    for buf in (0, 1):                              # both buffers, like a flip
        m.mem.fb[buf][:] = enc
    check("written through the deck framebuffer",
          bytes(m.mem.fb[0]) == enc and bytes(m.mem.fb[1]) == enc)
    check("scan-out reads the view back",
          bytes(m.mem.fb[shown_index(m)]) == enc)

    got = rgb888(bytes(m.mem.fb[idx]))
    d = np.abs(got.astype(np.int16) - np.asarray(img.convert("RGB"),
                                                 np.int16))
    check("survives RGB565 (panel limit 7/255)", int(d.max()) <= 7,
          f"max {int(d.max())}, mean {d.mean():.2f}")

    diff = sum(1 for x, y in zip(stock, bytes(m.mem.fb[idx])) if x != y) / FB_BYTES
    check("replaces the stock screen", diff > 0.25, f"{diff * 100:.0f}% changed")

    ink = got.any(axis=2)                           # background is exactly 0
    for name, y0, y1 in BANDS[view]:
        band = ink[y0:y1]
        frac = band.sum() / band.size
        check(f"band has content: {name}", frac >= 0.004,
              f"{frac * 100:.1f}% ink")

    os.makedirs(outdir, exist_ok=True)
    p = os.path.join(outdir, f"{view}_{theme}.png")
    img.save(p)
    pp = p.replace(".png", "_panel.png")
    Image.fromarray(got).save(pp)
    both = Image.new("RGB", (W * 2 + 10, H), (30, 30, 30))
    both.paste(Image.fromarray(rgb888(stock)), (0, 0))
    both.paste(Image.fromarray(got), (W + 10, 0))
    both.save(p.replace(".png", "_compare.png"))
    print(f"  stock | view: {p.replace('.png', '_compare.png')}", flush=True)
    return all(checks), checks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--view", default="both", choices=("3000", "1500x", "both"))
    ap.add_argument("--theme", default="stock")
    ap.add_argument("--track", default=V.DEF_DIR,
                    help="rekordbox ANLZ dir (default: the mock-up's track)")
    ap.add_argument("--ckpt", default=os.path.join(ROOT, "cache",
                                                   "emu_track_loaded.pkl"))
    ap.add_argument("--out", default=os.path.join(ROOT, "screenshots/view_deck"))
    a = ap.parse_args()
    if not os.path.exists(a.ckpt):
        sys.exit(f"STOP: no deck snapshot at {a.ckpt}. This test needs a deck "
                 "with a track loaded (see tools/boot_realusb.py / deck_session).")
    views = ("3000", "1500x") if a.view == "both" else (a.view,)
    print(f"deck snapshot: {a.ckpt}")
    print(f"track: {a.track}")
    m = Machine.load(a.ckpt)
    results = [run_view(v, a.theme, a.track, m, a.out) for v in views]
    ok = all(r[0] for r in results)
    total = sum(len(r[1]) for r in results)
    good = sum(sum(r[1]) for r in results)
    print(f"\nRESULT: {'PASS' if ok else 'FAIL'} ({good}/{total} checks)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
