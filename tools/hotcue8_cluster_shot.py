#!/usr/bin/env python3
"""hotcue8_cluster_shot.py FIXTURE OUT.png [LOOK] -- EMULATOR picture: overview cue
flags with cues close together (fixture: HC_TIMES=... HC_LAYOUT=rekordbox
tools/hotcue8_emu.py). Rows: the deck's own, ours page 1, 2, 3, A-C STOCK."""
import os, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
import numpy as np                       # noqa: E402
from PIL import Image                    # noqa: E402
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
import perform_pads as PP, mysettings as MS, hotcue8_test as T, hotcue8_markers_test as M   # noqa: E402,E401
m = Machine.load(sys.argv[1]); mem = m.mem; run = lambda n: m.cpu.run(limit=int(n))   # noqa: E731
code, hs = T.build() if os.environ.get("NOBUILD") != "1" else (open("build/hotcue8/hc.bin", "rb").read(), T.syms() if hasattr(T, "syms") else M.syms("build/hotcue8/hc.syms"))
PP.install(mem); T.install_hc(mem, code, hs)
if sys.argv[3:]:
    import emuinst; emuinst.install(mem, sys.argv[3])
rows = []


def shot():
    a = M.screen(m); s = a[392:466] if not sys.argv[3:] else a[384:474]
    rgb = np.stack([(s >> 11) << 3, (s >> 5 & 63) << 2, (s & 31) << 3], -1).astype("uint8")
    rows.append(rgb[:, 60:460])


mem.w8(MS.MSOFF, 1); run(40e6)
mem.dev.panel_frame = panl.build_frame(touch=(709, 37)); run(40e6); mem.dev.panel_frame = panl.build_frame()   # PERFORM
for _ in range(12):
    run(30e6)
    if mem.r32(0x0BA371D4) == 7: break
run(60e6)
print("screen", mem.r32(0x0BA371D4)); shot()
mem.w8(MS.MSOFF, 0)
for page, cm in ((0, 0), (1, 0), (2, 0), (0, 1)):
    mem.w8(MS.MSHCCOL, cm)
    m_ = mem.r8(hs["HCPAGE"]) if "HCPAGE" in hs else mem.r8(PP.HCPAGE)
    while m_ != page:                        # as the pads' tab does it
        mem.w32(0x0BA371D4, mem.r32(0x0BA371D4)); T_ = PP.HCPAGE; mem.w8(T_, page); m_ = page
    run(70e6); shot()
im = Image.fromarray(np.concatenate(rows)); im.resize((im.width * 3, im.height * 3), 0).save(sys.argv[2]); print("saved")
