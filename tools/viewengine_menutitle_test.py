#!/usr/bin/env python3
"""viewengine_menutitle_test.py [LOOK] -- MENU on the player screen: its pop-up's
heading (LOAD PREVIOUS TRACK, or GRID ADJUST in the beat grid mode) must not
become the song's name in a look (found by tools/monkey_test.py, 2026-12-29)."""
import os, subprocess, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
import emuinst                           # noqa: E402
from ghosttap_emu import fb_png          # noqa: E402
V = sys.argv[1] if len(sys.argv) > 1 else "3000"
subprocess.run(["sh", "tools/viewengine/build.sh"], check=True, stdout=subprocess.DEVNULL)
sym = {x.split()[2]: int(x.split()[0], 16) for x in subprocess.run(["work/sh-tools/bin/sh-elf-nm", "build/viewengine/ve.elf"], capture_output=True, text=True).stdout.splitlines() if len(x.split()) == 3}
m = Machine.load("cache/user_icbto_playing.pkl"); mem = m.mem
emuinst.install(mem, V)
def run(n, *k): mem.dev.panel_frame = panl.build_frame(keys=list(k)); m.cpu.run(limit=int(n))
def name(): return "".join(iter(lambda i=iter(range(48)): chr(mem.r16(sym["_wt"] + 2 * next(i))), "\0"))
bad = 0
def chk(what, t):
    global bad
    ok = name() == t and t.startswith("I Could Be"); bad += not ok
    fb_png(m, f"screenshots/menutitle_{V}_{what.replace(' ', '_')}.png")
    print("  ok  " if ok else "  FAIL", what, "-", name(), "| pop-up flag", mem.r32(0x0BA371E4))
run(60e6); run(14e6, "Browse"); run(150e6); run(14e6, "Browse"); run(200e6); t = name()
chk("start", t)
for i in range(3):                       # quickly, too: the heading is drawn at another moment each time
    run(14e6, "MenuUtility"); run((120e6, 8e6, 25e6)[i]); chk(f"menu open {i}", t)
    run(14e6, "MenuUtility"); run((120e6, 8e6, 60e6)[i]); chk(f"menu closed {i}", t)
run(260e6, "RotaryPush"); run(60e6); chk("grid mode", t)
run(14e6, "MenuUtility"); run(120e6); chk("grid menu", t)
run(14e6, "MenuUtility"); run(120e6); chk("grid menu closed", t)
print("RESULT:", "FAIL" if bad else "PASS"); sys.exit(bool(bad))
