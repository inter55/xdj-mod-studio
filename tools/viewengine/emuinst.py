"""emuinst.py -- put the CDJ screens into an emulated deck (tests, app)."""
import os
import listview
import lookfont
import viewstyles

FLUSH, TPOOLS, TOUCH = 0x08C92E20, (0x08C2F8FC, 0x08C31FC4), 0x08D5278C
PAINT, ARTS = 0x08DC4A6C, (0x08B801A0, 0x08B8F1C4, 0x08B8F370)
DATA, DATA7, DATA8 = 0xD000, 0x09AE0000, 0x09B40000   # player (engine + DATA), PERFORM, menu pages


CODE2 = 0x099F8000                                     # ve2.bin: the engine's rarely used functions


def code(d="build/viewengine"):
    """[(address, bytes)] of the engine; builds before 2026-12-28 have one piece"""
    r = [(syms(d)["ve_head"], open(d + "/ve.bin", "rb").read())]
    if os.path.exists(d + "/ve2.bin"):
        r.append((CODE2, open(d + "/ve2.bin", "rb").read()))
    return r


def syms(d="build/viewengine"):
    return {x.split()[2].lstrip("_"): int(x.split()[0], 16) for x in open(d + "/ve.syms")}


def install(mem, view, perform=True, d="build/viewengine", clock=True):
    s = syms(d)
    base = s["ve_head"]
    assert s["end"] <= base + 0xCFC0, "the engine runs into the design"
    for a, b in ((lookfont.BASE, open(os.path.join(d, "..", "lookfont", "lf.bin"), "rb").read()), (lookfont.DATA, lookfont.build(view))):
        for i, x in enumerate(b):
            mem.w8(a + i, x)
    for a, b in (*code(d), (base + DATA, viewstyles.compile_view(view)[0]),
                 (DATA7, viewstyles.compile_view(view, True)[0] if perform else b""),
                 (DATA8, listview.compile_list(view)[0] if perform else b"")):
        for i, x in enumerate(b):
            mem.w8(a + i, x)
    mem.w32(s["ve_blob"], base + DATA)
    mem.w32(s["ve_blob7"], DATA7 if perform else 0)
    mem.w32(s["ve_blob8"], DATA8 if perform else 0)
    mem.w32(s["ve_prev"], mem.r32(FLUSH)); mem.w32(s["ve_tprev"], mem.r32(TPOOLS[0]))
    mem.w32(s["ve_ttprev"], mem.r32(TOUCH)); mem.w32(TOUCH, s["ve_touch"])
    mem.w32(PAINT, s["ve_paint"]); [mem.w32(a, s["ve_artid"]) for a in ARTS]
    if clock:
        mem.w32(s["ve_clk_s"], 75000); mem.w32(s["ve_clk_sys"], mem.r32(0x0B704A80))
    mem.w32(FLUSH, s["ve_entry"])
    for p in TPOOLS:
        mem.w32(p, s["ve_txt"])
    return s
