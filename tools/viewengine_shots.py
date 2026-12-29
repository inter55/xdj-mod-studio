"""viewengine_shots.py LOOK[+day]... -- pictures of the looks for the app and the
website: drawn by the deck's own engine in the emulator, with the made-up
track of view_mockup.demo_song .
-> studio/assets/looks/LOOK_main.png, LOOK_perform.png"""
import os
import subprocess
import sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from PIL import Image                                    # noqa: E402
from emu.machine import Machine                          # noqa: E402
from emu import panl                                     # noqa: E402
from ghosttap_emu import fb_png                          # noqa: E402
import emuinst                                           # noqa: E402
import repro_freeze as RF
import rgb_overview as RO                                # noqa: E402
import view_mockup as V                                  # noqa: E402
import viewstyles as VS                                  # noqa: E402

OUT = os.environ.get("SHOTS_OUT", "studio/assets/looks")
os.makedirs(OUT, exist_ok=True)
# the shape of a real, analysed track looks like music (2026-12-13: the made-up
# one did not); its name is replaced
SRC = os.environ.get("ANLZ") or os.path.join(V.STICK, "PIONEER/USBANLZ/P036/0000BE5C")
w7, w6, _, _, _ = V.load(SRC) if os.path.isdir(SRC) else V.demo_song()
nm = {x.split()[2].lstrip("_"): int(x.split()[0], 16) for x in subprocess.run(
    ["work/sh-tools/bin/sh-elf-nm", "build/viewengine/ve.elf"], capture_output=True, text=True).stdout.splitlines()
    if len(x.split()) == 3}


def poke(mem, at, rows, n):
    """the analysis entries behind a section header (big-endian length at +4)"""
    hl = int.from_bytes(bytes(mem.r8(at + 4 + i) for i in range(4)), "big")
    for i in range(n):
        r = rows[i % len(rows)]
        for k in range(3):
            mem.w8(at + hl + 3 * i + k, int(r[k]))


def demo_cover(n=448):
    """a made-up cover for the made-up track (nobody's artwork)"""
    from PIL import ImageDraw, ImageFont
    im = Image.new("RGB", (n, n)); d = ImageDraw.Draw(im); u = n / 112
    for y in range(n):
        k = y / n; d.line((0, y, n, y), fill=(int(28 + 215 * k), int(12 + 70 * k * k), int(70 + 60 * k)))
    d.ellipse((26 * u, 22 * u, 86 * u, 82 * u), fill=(255, 196, 92))
    for i in range(5): d.rectangle((0, (52 + 6 * i) * u, n, (53 + 6 * i + i * .5) * u), fill=(120 + 20 * i, 30, 100))
    d.polygon([(56 * u, 66 * u), (10 * u, n), (102 * u, n)], fill=(22, 14, 40)); d.polygon([(56 * u, 70 * u), (54 * u, n), (58 * u, n)], fill=(255, 220, 160))
    f = ImageFont.truetype("tools/fonts/Outfit-VF.ttf", int(11 * u)); f.set_variation_by_axes([800]); d.text((6 * u, 4 * u), "MIDNIGHT\nDRIVE", font=f, fill=(255, 255, 255), spacing=0)
    return im


def cover(mem):
    im = demo_cover()
    for at, n in ((nm.get("art_big", 0x09BD2000), 112), (0x09BC2000, 56)):
        for i, (r, g, b) in enumerate(im.resize((n, n), Image.LANCZOS).getdata()):
            mem.w16(at + 2 * i, (r >> 3) << 11 | (g >> 2) << 5 | b >> 3)
    mem.w32(nm["art_have"], 1); mem.w32(nm["art_ver"], mem.r32(nm["art_ver"]) + 1)


def one(view):
    day = isinstance(view, str) and view.endswith("+day")
    if isinstance(view, str) and view.replace("+day", "").endswith(".json"):       # a design of the Theme Builder
        import json
        view = json.load(open(view.replace("+day", ""))); name = view["name"] + ("_day" if day else "")
        if day: view["day"] = True
    else:
        name = view.replace("+day", "_day")
    m = Machine.load(os.environ.get("SNAP", "cache/user_icbto_playing.pkl"))
    mem = m.mem
    RF.install(m, {"core", "pads", "hc", "stems", "touchfx"})
    run = lambda n: m.cpu.run(limit=int(n))              # noqa: E731
    emuinst.install(mem, view)
    run(80e6)
    for a, t in ((0x09D283E0, "Midnight Drive"), (0x09D285E0, "The Examples")):
        for i, c in enumerate(t + "\0" * 4):
            mem.w16(a + 2 * i, ord(c))
    # every copy of the snapshot track's own name (the deck's title bar has one
    # too, and a tag that differs from it is not shown)
    want, new = "I Could Be The One".encode("utf-16-le"), ("Midnight Drive" + "\0" * 40).encode("utf-16-le")
    hits = 0
    for a in range(0x09000000, 0x0C800000, 0x10000):
        b = bytes(mem.r8(a + i) for i in range(0x10000 + len(want))) if mem.r32(a) is not None else b""
        at = b.find(want)
        while at >= 0:
            for i, c in enumerate(new):
                mem.w8(a + at + i, c)
            hits += 1
            at = b.find(want, at + 2)
    assert hits, "the snapshot's title was not found"
    mem.w8(RO.MODE_ADDR, 2)                                    # RGB would draw the snapshot's own track
    n7 = min(0x40000 // 3 - 10, mem.r32(0x0BA3C050))
    # the snapshot plays ~5 s in: start the picture at the drop
    import numpy as np
    # the snapshot plays ~5 s in: put the busiest bars there, on a beat
    at = int(os.environ.get("AT", 0)) or int(np.argmax(np.convolve(w7.sum(1), np.ones(1500), "valid")) / 281.25) * 281.25 / 1
    at = int(at)
    poke(mem, 0x09B80000, np.concatenate([w7[at:], w7[:at]]), n7)
    k = int(at * 1200 / len(w7))
    poke(mem, 0x09BC0000, w6, 1200)
    # this snapshot's track has the older 2-byte waveform: say "3 bands" now
    mem.w32(nm["ve_src7"], 7); mem.w32(nm["ve_ok7"], n7); mem.w32(nm["s7_sh"], 0)
    mem.w32(nm["ve_src6"], 6); mem.w32(nm["ve_ok6"], 1200)
    ov = np.sort(w6[:, 2] + w6[:, 0] * .72 + w6[:, 1] * .26)
    mem.w32(nm["nt6"], int(ov[1176]))
    for k in range(3):                                   # = ve.c band_gain
        mem.w32(nm["k7"] + 4 * k, (256, 184, 67)[k] * 256 // int(np.percentile(w7[:, (2, 0, 1)[k]], 99)))
    mem.w32(nm["rg_valid"], 0)
    for k in range(8):
        if nm.get("ov_ver"):
            mem.w32(nm["ov_ver"] + 4 * k, 0)
    if not isinstance(view, str): cover(mem)
    run(60e6)
    fb_png(m, f"{OUT}/{name}_main.png")
    if os.environ.get("MAINONLY"): return
    L = VS.layout(view.replace("+day", "") if isinstance(view, str) else {k: v for k, v in view.items() if k != "day"})
    r = L.have["perform"]
    mem.dev.panel_frame = panl.build_frame(touch=((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)); run(14e6)
    mem.dev.panel_frame = panl.build_frame(); run(150e6)
    fb_png(m, f"{OUT}/{name}_perform.png")
    for k in ("main", "perform"):
        p = f"{OUT}/{name}_{k}.png"
        im = Image.open(p).convert("RGB")
        if im.size != (800, 480):
            im = im.crop((0, 0, 800, 480))
        im.quantize(192, dither=0).save(p, optimize=True)
        print(p, os.path.getsize(p))


for v in sys.argv[1:]:
    one(v)
