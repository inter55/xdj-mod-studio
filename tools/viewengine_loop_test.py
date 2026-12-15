#!/usr/bin/env python3
"""viewengine_loop_test.py LOOK... -- the loop in orange on the big waveform:
appears with a beat loop at the deck's own loop points, stays on the player
screen, goes with RELOOP/EXIT."""
import os, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
import numpy as np                           # noqa: E402
from PIL import Image                        # noqa: E402
from emu.machine import Machine              # noqa: E402
from emu import panl                         # noqa: E402
from ghosttap_emu import fb_png              # noqa: E402
import emuinst, cdjview, viewstyles as VS, repro_freeze as RF   # noqa: E402
OUT = os.environ.get("OUT", "screenshots/viewengine"); bad = []
REC = 0x0BA6D0E4


def one(look):
    m = Machine.load(os.environ.get("SNAP", "cache/user_icbto_playing.pkl")); mem = m.mem
    run = lambda n: m.cpu.run(limit=int(n))  # noqa: E731
    RF.install(m, {"core", "pads", "hc", "stems", "touchfx"}); emuinst.install(mem, look); run(80e6)

    def tap(r):
        mem.dev.panel_frame = panl.build_frame(touch=((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)); run(14e6)
        mem.dev.panel_frame = panl.build_frame(); run(150e6)

    def orange(tag):                          # columns whose background is the loop colour
        f = f"{OUT}/loop_{look}_{tag}.png"; fb_png(m, f)
        a = np.asarray(Image.open(f).convert("RGB"))[62:320].astype(int)
        hit = ((abs(a - (156, 85, 0)).sum(2) < 24) | (abs(a - (255, 203, 181)).sum(2) < 24)).sum(0)
        return int((hit > 8).sum())

    def chk(ok, t):
        print("ok " if ok else "BAD", look, t, flush=True)
        if not ok: bad.append(f"{look}: {t}")
    L, R = VS.layout(look), VS.layout(look, True)
    it = {(r["k"], r["idx"]): r["box"] for r in R.rec if r["kind"] == "item"}
    tabs = dict(zip(cdjview.TABS, [it[(cdjview.K_TAB, i)] for i in range(1, 7)]))
    chk(orange("none") == 0, "no loop: nothing marked")
    tap(L.have["perform"]); tap(tabs["BEAT LOOP"]); tap(it[(cdjview.K_STOCK, 5)])
    n, rec = orange("perform"), [mem.r32(REC + 4 * i) for i in range(3)]
    chk(rec[0] & 8 and n > 8, f"beat loop on PERFORM: {n} px marked, deck {rec}")
    tap(R.have["perform"]); run(120e6); a = orange("main"); chk(a > 8, f"player screen: {a} px marked")
    mem.dev.panel_frame = panl.build_frame(keys=["ReloopExit"]); run(14e6); mem.dev.panel_frame = panl.build_frame(); run(200e6)
    chk(not mem.r32(REC) & 8 and orange("exit") == 0, "RELOOP/EXIT: mark gone")


for v in sys.argv[1:]: one(v)
print("RESULT:", "FAIL " + "; ".join(bad) if bad else "PASS")
