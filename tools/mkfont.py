#!/usr/bin/env python3
"""mkfont.py -- the XDJ-1000MK2's system font on the XDJ-700 (RAM mod).

    mkfont.py emu [SNAP]      emulator: install, open BROWSE, before/after PNGs
                              (screenshots/mkfont/), check glyphs come from the MK2

The font and its tables are read from the user's own 1000MK2 firmware image
(MK2_IMG, default XDJ-1000/MAIN1000.img = the decoded app of XDJ1KMK2.UPD
v1.45; tools/unpack_1000.py makes it): never shipped. Module: tools/mkfont/.
"""
import hashlib
import os
import struct
import sys
sys.path[:0] = [".", "tools"]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MK2_IMG = os.environ.get("MK2_IMG", os.path.join(ROOT, "XDJ-1000", "MAIN1000.img"))
MK2_SHA = "46aaaed9"                 # prefix of the decoded v1.45 app's sha256
MK2_BASE = 0x08000000
MK2_FONT0, MK2_FONT_LEN = 0x0961232C, 0x1378E
MK2_TABLES = 0x095CA3D8              # 5 x 256 x {u32 width, u32 offset}

REC_METRICS, REC_GLYPH = 0x09D30300, 0x09D30304      # RAM copy of format 3
STOCK_METRICS, STOCK_GLYPH = 0x08C28296, 0x08C2841C
GETTER_PTR, GETTER_LIT, STOCK_GETTER = 0x0A4EDFD4, 0x08C2F92C, 0x08C2F68C
DESC, NDESC = 0x0E73366C, 18


def syms():
    s = {}
    for ln in open(os.path.join(ROOT, "build/mkfont/mf.syms")):
        a, _, n = ln.split()
        s[n.lstrip("_")] = int(a, 16)
    return s


def mk2_data():
    img = open(MK2_IMG, "rb").read()
    if not hashlib.sha256(img).hexdigest().startswith(MK2_SHA):
        sys.exit("not the decoded XDJ-1000MK2 v1.45 app image")
    font = img[MK2_FONT0 - MK2_BASE:MK2_FONT0 - MK2_BASE + MK2_FONT_LEN]
    tables = img[MK2_TABLES - MK2_BASE:MK2_TABLES - MK2_BASE + 5 * 0x800]
    return font, tables


def plan(mem_r32, mem_rb):
    """[(addr, bytes)] in install order; arming words last."""
    s = syms()
    blob = open(os.path.join(ROOT, "build/mkfont/mf.bin"), "rb").read()
    font, tables = mk2_data()
    assert mem_r32(REC_METRICS) == STOCK_METRICS, f"metrics handler {mem_r32(REC_METRICS):#x} not stock"
    assert mem_r32(REC_GLYPH) == STOCK_GLYPH, f"glyph handler {mem_r32(REC_GLYPH):#x} not stock"
    getter = mem_r32(GETTER_PTR)
    assert getter == STOCK_GETTER or getter == s["mf_getter"], f"getter {getter:#x}"
    w = []
    p32 = lambda v: struct.pack("<I", v)
    base = s["mf_head"]
    w.append((base, blob))
    w.append((s["mf_font"], font + bytes((-len(font)) % 4)))
    w.append((s["mf_tables"], tables))
    w.append((s["mf_prev_metrics"], p32(STOCK_METRICS)))
    w.append((s["mf_prev_glyph"], p32(STOCK_GLYPH)))
    w.append((s["mf_prev_getter"], p32(STOCK_GETTER)))
    # descriptors: Latin (charset 4) and Cyrillic (6) sets -> handle 9, MK2 cell, AA
    for i in range(NDESC):
        a = DESC + 16 * i
        d = bytearray(mem_rb(a, 16))
        if d[5] in (4, 6):
            d[0] = d[1] = 0x1B
            d[6] = 1
            d[12:16] = p32(9)
            w.append((a, bytes(d)))
    w.append((GETTER_PTR, p32(s["mf_getter"])))
    w.append((GETTER_LIT, p32(s["mf_getter"])))
    w.append((REC_METRICS, p32(s["mf_metrics"])))
    w.append((REC_GLYPH, p32(s["mf_glyph"])))
    return w


def emu():
    import numpy as np
    from PIL import Image
    from emu.machine import Machine
    from emu import panl
    snap = sys.argv[2] if len(sys.argv) > 2 else "cache/emu_mainscreen.pkl"
    os.makedirs("screenshots/mkfont", exist_ok=True)

    def shot(m, path):
        reg = m.mem.dev.reg
        base = sum(reg.get(0xFE940430 + i, 0) << (8 * i) for i in range(4))
        idx = 1 if (base & 0x1FFFFFFF) == 0x0E83B800 else 0
        a = np.frombuffer(bytes(m.mem.fb[idx]), "<u2").astype(np.uint32).reshape(480, 800)
        rgb = np.dstack([((a >> 11) & 31) * 255 // 31, ((a >> 5) & 63) * 255 // 63,
                         (a & 31) * 255 // 31]).astype(np.uint8)
        Image.fromarray(rgb).save(path)
        return rgb

    out = {}
    for kind in ("stock", "mk2"):
        m = Machine.load(snap)
        mem, c, dev = m.mem, m.cpu, m.mem.dev
        if kind == "mk2":
            rb = lambda a, n: bytes(mem.r8(a + i) for i in range(n))
            for a, b in plan(mem.r32, rb):
                for i, x in enumerate(b):
                    mem.w8(a + i, x)
        c.run(limit=50_000_000)
        dev.panel_frame = panl.build_frame(keys=["Browse"])
        c.run(limit=20_000_000)
        dev.panel_frame = panl.build_frame()
        c.run(limit=300_000_000)
        out[kind] = shot(m, f"screenshots/mkfont/browse_{kind}.png")
        if kind == "mk2":
            s = syms()
            calls = [mem.r32(s["mf_calls"] + 4 * i) for i in range(4)]
            print("calls metrics/glyph/fallback/aa-writer:", calls)
    diff = int((out["stock"] != out["mk2"]).any(axis=2).sum())
    print(f"pixels changed on BROWSE: {diff}")
    ok = diff > 2000 and calls[1] > 100 and calls[3] > 0
    print("RESULT:", "PASS" if ok else "FAIL", "(look at screenshots/mkfont/*.png)")
    return ok


if __name__ == "__main__":
    if sys.argv[1:2] == ["emu"]:
        sys.exit(0 if emu() else 1)
    print(__doc__)
