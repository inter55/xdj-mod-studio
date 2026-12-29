#!/usr/bin/env python3
"""viewengine_plain_test.py LOOK... -- EMULATOR: a playing track WITHOUT colour data
(cache/emu_fxbig_playing.pkl) in a look: the big waveform is drawn by the look, on
its own background, and its shape is the deck's own list of heights at that place."""
import os, sys                                                       # noqa: E401
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
import numpy as np                       # noqa: E402
from PIL import Image                    # noqa: E402
from emu.machine import Machine          # noqa: E402
from ghosttap_emu import fb_png          # noqa: E402
import emuinst                           # noqa: E402
bad = 0
BLUE = bool(os.environ.get("BLUE"))         # the same track WITH its data, WAVEFORM COLOR on BLUE/THEME
for look in sys.argv[1:] or ["retro+day"]:
    m = Machine.load("cache/emu_fxbig_playing.pkl"); mem = m.mem
    emuinst.install(mem, look, clock=False)
    s = emuinst.syms("build/viewengine")
    if not BLUE:                          # (its overview no longer fits the cache: like a track over LINK)
        for i in range(300, 400): mem.w8(0x0BA3BCCC + 2 * i, 0)
    m.cpu.run(limit=700_000_000 if not BLUE else 900_000_000)
    out = f"screenshots/{'blue' if BLUE else 'plain'}_{look}.png"; fb_png(m, out)
    a = np.array(Image.open(out).convert("RGB")).astype(int)
    blob = emuinst.addr.VE_BLOB if hasattr(emuinst, "addr") else None
    y = range(150, 260); band = a[150:290, 20:780]
    dark = (band.sum(2) < 60).mean()
    day = look.endswith("+day")
    col = (np.abs(band - np.median(band.reshape(-1, 3), axis=0)).sum(2) > 90).mean(0)
    busy = (col > .02).mean()
    ok7 = mem.r32(s["ve_ok7"]); ok = (ok7 > 0) == BLUE and busy > .15 and (not day or dark < .25) and m.exc_total == 0
    print(("  ok   " if ok else "CHECK FAIL: ") + f"{look}: colour data {ok7}, columns drawn {busy:.2f}, black {dark:.2f}, exceptions {m.exc_total}", flush=True)
    bad += not ok
print("RESULT:", "FAIL" if bad else "PASS"); sys.exit(bool(bad))
