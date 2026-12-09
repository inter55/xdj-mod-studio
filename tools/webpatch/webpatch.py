"""webpatch.py -- the website patcher's Python side (runs in the browser
through Pyodide, and here on the Mac to make the allow-list).

The user's own official XDJ-700 v1.15 update file goes in; the page never
uploads it. The real flash-file builder (tools/permanent_build.py) runs
unchanged except for two inputs a browser cannot make: the PERFORM pads'
glyph tables (pre-rendered, font_*.bin) and the pad artwork (our own
synthesized pattern, emu/fwhome.synth_pad_edges, instead of pixels cut from
a booted screen). XDJ_WEB_DATA / XDJ_FW_DIR point at those.

SAFETY: the input is one fixed file, so a preset always gives the same
firmware image. image_hash() fingerprints the DECODED main image with the
version record set back to "1.16" (so the user may pick any version
number); tools/webpatch/bundle.py builds every preset here, boot-tests it
in the emulator and records the fingerprint, and the page refuses a file
whose fingerprint is not on that list.
"""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# name -> (title, build() keyword arguments). Every one must FIT the flash
# slot (build() refuses otherwise) and is boot-tested by bundle.py.
PRESETS = {
    "loader": ("USB-stick mods loader (stock firmware + the stick reader)",
               dict(stick_loader=True)),
    "stock": ("Back to stock (official firmware, new version number)",
              dict(stock_only=True)),
    "colours": ("Colour waveforms + PERFORM pads + UTILITY rows",
                dict(pads=True, versions=False, extras=("utility", "centre"))),
    "full": ("Colour waveforms, pads, 8 hot cues, phase meter, UTILITY rows",
             dict(pads=True, versions=False,
                  extras=("utility", "centre", "phasemeter", "hotcue8"))),
    "touchfx": ("Touch FX + live key shift, pads, UTILITY rows",
                dict(pads=True, versions=False, extras=("utility", "touchfx"))),
}
MODES = ("rgb", "3band", "blue")
NEEDS_MODE = ("colours", "full", "touchfx")


def setup(root):
    """paths for the bundled checkout at ROOT (also used on the Mac)"""
    os.environ["XDJ_ROOT"] = root
    os.environ["XDJ_WEB_DATA"] = os.path.join(root, "webdata")
    os.environ["XDJ_FW_DIR"] = os.path.join(root, "webdata")
    for p in (os.path.join(root, "tools"), root):
        if p not in sys.path:
            sys.path.insert(0, p)


def image_hash(upd):
    """fingerprint of the main firmware image inside a built file, version
    record normalised to 1.16 (the user's version number does not matter)"""
    import fwtool
    import lzss_boot as L
    import permanent_build as P
    raw = open(upd, "rb").read()
    # full file = MAIN + PANL sections; XDJ700M.UPD = the MAIN section alone
    secs = fwtool.parse(upd)[1] if b"XDJ-700     PANL" in raw else [fwtool.Section(raw)]
    m = secs[0]
    hdr, ln = max(m.blocks(), key=lambda t: t[1])
    dec = bytearray(L.decode(bytes(m.img[hdr + 4:hdr + 4 + ln])))
    dec[P.VERSION_AT:P.VERSION_AT + 4] = b"1.16"
    return hashlib.sha256(bytes(dec)).hexdigest()


def build(stock, out, preset, mode="rgb", banner="1.16", main_only=False, log=print):
    import permanent_build as P
    if preset not in PRESETS:
        raise SystemExit(f"unknown preset {preset}")
    kw = dict(PRESETS[preset][1])
    if preset in NEEDS_MODE:
        if mode not in MODES:
            raise SystemExit(f"unknown waveform mode {mode}")
        kw["mode"] = mode
    P.build(stock, out, banner=banner, main_only=main_only, log=log, **kw)
    return image_hash(out)


def key(preset, mode):
    return f"{preset}:{mode if preset in NEEDS_MODE else '-'}"
