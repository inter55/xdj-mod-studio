#!/usr/bin/env python3
"""viewengine_title_test.py -- the right track name when the deck's other tag
record still holds the last track's (deck 2026-12-13: MP3 after AIFF)."""
import os, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine              # noqa: E402
from ghosttap_emu import fb_png              # noqa: E402
import emuinst                               # noqa: E402
import numpy as np                           # noqa: E402
from PIL import Image                        # noqa: E402
ok = True
for snap, other, name in (("cache/emu_dsp_playing7.pkl", 0x09D283E0, "MP3, old AIFF name left"),
                          ("cache/user_icbto_playing.pkl", 0x09D2934C, "AIFF, old MP3 name left")):
    pics = []
    for stale in (0, 1):
        m = Machine.load(snap); mem = m.mem
        for i, c in enumerate(("My Feelings for You" if stale else "").ljust(32, "\0")): mem.w16(other + 2 * i, ord(c))
        s = emuinst.install(mem, "1500x"); m.cpu.run(limit=120_000_000)
        f = os.environ.get("TMPDIR", "/tmp") + f"/title{stale}.png"; fb_png(m, f)
        pics.append(np.asarray(Image.open(f).convert("RGB"))[3:28, 108:380].astype(int))
    same, ink = not (pics[0] != pics[1]).any(), int((pics[1].sum(2) > 500).sum())
    print(("  ok   " if same and ink > 150 else "  BAD  ") + f"{name}: title unchanged by it, {ink} bright px"); ok &= same and ink > 150
print("RESULT:", "PASS" if ok else "FAIL")
