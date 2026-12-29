#!/usr/bin/env python3
"""viewengine_test.py -- EMULATOR: the deck draws a Studio screen design.
Compiles a design (preset name or .json), installs build/viewengine/ve.bin +
the blob, chains the flush and text pools, runs the deck playing a track,
saves screenshots/viewengine/<name>_N.png and checks:
  * the engine draws (full paint once per layer buffer, then only fields)
  * the time field changes as the track plays
  * MODS OFF -> nothing drawn; BROWSE -> nothing drawn

    .venv/bin/python tools/viewengine_test.py [DESIGN] [SNAPSHOT]
"""
import os, sys, subprocess
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
from ghosttap_emu import fb_png          # noqa: E402
import compile as C                      # noqa: E402
import json                              # noqa: E402

DESIGN = sys.argv[1] if len(sys.argv) > 1 else "studio"
SNAP = sys.argv[2] if len(sys.argv) > 2 else "cache/user_icbto_playing.pkl"
FLUSH, TPOOLS = 0x08C92E20, (0x08C2F8FC, 0x08C31FC4)
MSOFF, MODEW = 0x081DBDF1, 0x0BA371D4
OUT = "screenshots/viewengine"


def syms():
    s = {}
    for ln in open("build/viewengine/ve.syms"):
        a, _, n = ln.split()
        s[n.lstrip("_")] = int(a, 16)
    return s


def main():
    subprocess.run(["sh", "tools/viewengine/build.sh"], check=True, stdout=subprocess.DEVNULL)
    import viewstyles as VS
    v = DESIGN.replace("cdj-", "")
    if v in ("3000", "1500x") or v in VS.STYLES:       # the built-in styles
        R = VS.layout(v)
        have = R.have
        blob, preview = VS.compile_view(v)
    else:
        spec = json.load(open(DESIGN)) if os.path.isfile(DESIGN) else C.S.PRESETS[DESIGN]
        blob, preview = C.compile_spec(spec)
        have = C.S.controls_of(spec)
    name = os.path.splitext(os.path.basename(DESIGN))[0]
    os.makedirs(OUT, exist_ok=True)
    preview.save(f"{OUT}/{name}_background.png")
    m = Machine.load(SNAP)
    mem = m.mem
    run = lambda n: m.cpu.run(limit=n)                  # noqa: E731
    s = syms()
    base = s["ve_head"]
    data = base + 0xD000
    code = open("build/viewengine/ve.bin", "rb").read()
    for a in range(base, data + len(blob) + 4, 4):
        assert mem.r32(a) == 0, f"area not empty at {a:#x}"
    import emuinst
    for a, b in emuinst.code():
        for i, x in enumerate(b):
            mem.w8(a + i, x)
    for i, x in enumerate(blob):
        mem.w8(data + i, x)
    mem.w32(s["ve_blob"], data)
    mem.w32(s["ve_clk_s"], 20 * 3600 + 46 * 60)       # a wall clock like the installer sets
    mem.w32(s["ve_clk_sys"], mem.r32(0x0B704A80))
    mem.w32(s["ve_prev"], mem.r32(FLUSH))
    mem.w32(s["ve_tprev"], mem.r32(TPOOLS[0]))
    mem.w32(s["ve_ttprev"], mem.r32(0x08D5278C))     # the hit tester (the menu icon)
    mem.w32(0x08D5278C, s["ve_touch"]); mem.w32(0x08DC4A6C, s["ve_paint"]); mem.w32(0x08B801A0, s["ve_artid"])
    mem.w32(FLUSH, s["ve_entry"])
    for p in TPOOLS:
        mem.w32(p, s["ve_txt"])
    cnt = lambda k: mem.r32(s["ve_" + k])            # noqa: E731
    ok = True
    print(f"MODEW {mem.r32(MODEW)}  blob {len(blob)} B at {data:#x}")
    if os.environ.get("PWV7_DIR"):          # a 3-band stick: PWV7 + PWV6 in the analysis index
        import struct as st
        b = open(os.path.join(os.environ["PWV7_DIR"], "ANLZ0000.2EX"), "rb").read()
        ctx = mem.r32(0x09826BE4)
        idx = ctx + 0x13B8
        for tag, at in ((b"PWV7", 0x0FC00000), (b"PWV6", 0x0FC40000)):     # free in the emulator
            o = int.from_bytes(b[4:8], "big")
            while b[o:o + 4] != tag:
                o += int.from_bytes(b[o + 8:o + 12], "big")
            sec = b[o:o + int.from_bytes(b[o + 8:o + 12], "big")]
            assert all(mem.r32(at + i) == 0 for i in range(0, len(sec), 4096))
            for i, x in enumerate(sec):
                mem.w8(at + i, x)
            n = mem.r32(idx)
            e = idx + 4 + 16 * n
            mem.w32(e, 0); mem.w32(e + 4, st.unpack("<I", tag)[0]); mem.w32(e + 8, len(sec)); mem.w32(e + 12, at)
            mem.w32(idx, n + 1)
            print(f"{tag.decode()} ({len(sec)} B) added to the analysis index as entry {n}")
        mem.w32(s["ve_trk_hash"], 0)            # read the track data again
    if os.environ.get("SEEK_S") and "needle" in have:   # needle search: tap the overview there
        x0, y0, x1, y1 = have["needle"]
        ln = mem.r32(0x0BA3C050) / 150.0
        x = int(x0 + (x1 - x0) * float(os.environ["SEEK_S"]) / ln)
        print(f"pos before {mem.r32(0x0C0E6D20) / 1000:.1f} s; tapping the overview at x={x}")

        def press(**kw):
            mem.dev.panel_frame = panl.build_frame(**kw); run(12_000_000)
            mem.dev.panel_frame = panl.build_frame(); run(20_000_000)
        press(keys=("PlayPause",))                      # needle search works while paused
        press(touch=(x, (y0 + y1) // 2))
        print(f"pos after the tap {mem.r32(0x0C0E6D20) / 1000:.1f} s")
        press(keys=("PlayPause",))
        print(f"pos after {mem.r32(0x0C0E6D20) / 1000:.1f} s")
        name += "_drop"
    if os.environ.get("SEQ"):                          # quick frame run (flicker hunting)
        from PIL import Image
        strip = []
        for k in range(int(os.environ["SEQ"])):
            run(int(os.environ.get("SEQ_STEP", "3000000")))
            q = f"{OUT}/{name}_seq.png"
            fb_png(m, q)
            strip.append(Image.open(q).convert("RGB").crop((0, 100, 800, 340)))
        sheet = Image.new("RGB", (800, 240 * len(strip)))
        for k, im in enumerate(strip):
            sheet.paste(im, (0, 240 * k))
        sheet.save(f"{OUT}/{name}_seq.png")
        print("seq sheet", f"{OUT}/{name}_seq.png")
    for i in range(3):
        run(40_000_000)
        p = f"{OUT}/{name}_{i}.png"
        fb_png(m, p)
        print("pos_ms", mem.r32(0x0C0E6D20))
        print(p, {k: cnt(k) for k in ("draws", "full", "fields", "stripped", "moved", "txtskip", "bad", "ok7", "ok6", "src7", "src6", "cols", "ringfull", "same_fail", "zones_on", "lit_seen", "mk_builds", "mk_why", "mk_src", "mk_str")})
    if os.environ.get("VE_SAVE"):
        m.save(os.environ["VE_SAVE"])
    ok &= cnt("draws") > 0 and cnt("full") >= 1 and cnt("bad") == 0
    f0 = cnt("fields")
    run(40_000_000)
    print("fields redrawn in 40M steps:", cnt("fields") - f0, " full paints:", cnt("full"))
    ok &= cnt("fields") > f0 and cnt("full") <= 4
    menu = [r for r in (R.rec if DESIGN.startswith("cdj-") else []) if r["kind"] == "menu"]
    if menu:                                     # the drop-down row of 700-only buttons
        mrec = menu[0]
        zone = lambda k: [mem.r32(0x080D5D38 + 0x14 * k + 4 * i) for i in range(4)]   # noqa: E731
        print("closed: VINYL BRAKE zone", zone(8)); ok &= zone(8) == [0, 0, 0, 0]

        def tap(x, y):
            mem.dev.panel_frame = panl.build_frame(touch=(x, y)); run(12_000_000)
            mem.dev.panel_frame = panl.build_frame(); run(20_000_000)
        bx0, by0, bx1, by1 = mrec["burger"]
        tap((bx0 + bx1) // 2, (by0 + by1) // 2)
        print("after the menu icon: open", mem.r32(s["ve_menu"]), "VINYL BRAKE zone", zone(8))
        fb_png(m, f"{OUT}/{name}_menu.png")
        vb = have["vinyl brake"]
        ok &= mem.r32(s["ve_menu"]) == 1 and zone(8) == [vb[0], vb[1], vb[2] - vb[0], vb[3] - vb[1]]
        vb0 = mem.r8(0x0C0CCBA4)
        tap((vb[0] + vb[2]) // 2, (vb[1] + vb[3]) // 2)
        run(20_000_000)
        print("tapped VINYL BRAKE in the row: light", vb0, "->", mem.r8(0x0C0CCBA4),
              " open", mem.r32(s["ve_menu"]), "zone", zone(8))
        ok &= mem.r8(0x0C0CCBA4) != vb0 and mem.r32(s["ve_menu"]) == 0 and zone(8) == [0, 0, 0, 0]
        tap(52, 367)                               # the stock VINYL BRAKE spot: nothing now
        print("tap on the old VINYL BRAKE spot: light", mem.r8(0x0C0CCBA4))
        ok &= mem.r8(0x0C0CCBA4) != vb0
        tap((bx0 + bx1) // 2, (by0 + by1) // 2)     # open + tap outside = closed, nothing else
        tap(100, 240)
        print("open + tap outside: open", mem.r32(s["ve_menu"]))
        ok &= mem.r32(s["ve_menu"]) == 0
        fb_png(m, f"{OUT}/{name}_menu_closed.png")
    # touch zones follow the design: tap the design's BROWSE -> browse opens
    zb = [mem.r32(0x080D5D38 + 4 * k) for k in range(4)]
    print("BROWSE zone now", zb, "design", have.get("browse"))
    if "browse" in have:
        x0, y0, x1, y1 = have["browse"]
        ok &= zb[:2] == [x0, y0]
        mem.dev.panel_frame = panl.build_frame(touch=((x0 + x1) // 2, (y0 + y1) // 2)); run(12_000_000)
        mem.dev.panel_frame = panl.build_frame(); run(30_000_000)
        print("after tapping the design's BROWSE: MODEW", mem.r32(MODEW))
        fb_png(m, f"{OUT}/{name}_browse.png")
        ok &= mem.r32(MODEW) != 1
        zb2 = [mem.r32(0x080D5D38 + 4 * k) for k in range(4)]
        print("BROWSE zone on the browse screen (stock again):", zb2)
        ok &= zb2[:2] == [98, 10]
        mem.dev.panel_frame = panl.build_frame(touch=(165, 37)); run(12_000_000)   # stock BROWSE: back
        mem.dev.panel_frame = panl.build_frame(); run(30_000_000)
        print("back: MODEW", mem.r32(MODEW))
    mem.w8(MSOFF, 1); run(4_000_000)          # a frame already under way may finish
    d0 = cnt("draws"); run(20_000_000)
    print("MODS OFF draws +", cnt("draws") - d0); ok &= cnt("draws") == d0
    fb_png(m, f"{OUT}/{name}_modsoff.png")
    mem.w8(MSOFF, 0); run(20_000_000)
    fb_png(m, f"{OUT}/{name}_back.png")
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
