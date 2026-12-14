#!/usr/bin/env python3
"""viewengine_pages_test.py LOOK -- the menu pages (BROWSE, TAG LIST, INFO,
MENU, SEARCH, UTILITY) in a look, on the emulated deck with the real library.
Checks: the page design is up on each, the box's pictures were replaced, the
knob still moves the list, the player screen comes back.
Pictures: screenshots/viewengine/page_LOOK_*.png"""
import os, sys, subprocess
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine              # noqa: E402
from emu import panl                         # noqa: E402
from ghosttap_emu import fb_png              # noqa: E402
import emuinst                               # noqa: E402
if not os.environ.get("NOBUILD"):
    subprocess.run(["sh", "tools/viewengine/build.sh"], check=True, stdout=subprocess.DEVNULL)
V = sys.argv[1] if len(sys.argv) > 1 else "1500x"
m = Machine.load("cache/user_icbto_playing.pkl"); mem = m.mem
run = lambda n: m.cpu.run(limit=int(n))      # noqa: E731
SPEC = V
if V.endswith(".json"):                      # a design of your own
    import json
    SPEC, V = json.load(open(V)), os.path.basename(V)[:-5]
s = emuinst.install(mem, SPEC)
bad = []
OUT = os.environ.get("OUT", "screenshots/viewengine")


def chk(ok, t):
    print("  ok  " if ok else "  BAD ", t); sys.stdout.flush()
    if not ok: bad.append(t)


def key(k, hold=14e6, after=160e6):
    mem.dev.panel_frame = panl.build_frame(keys=[k]); run(hold)
    mem.dev.panel_frame = panl.build_frame(); run(after)


def rot(n):
    for _ in range(abs(n)):
        mem.w16(panl.ROTARY_COUNTER, (mem.r16(panl.ROTARY_COUNTER) + (1 if n > 0 else -1)) & 0xFFFF); run(16e6)
    run(60e6)


mode = lambda: mem.r32(0x0BA371D4)           # noqa: E731


def page(name, want):
    a, d = mem.r32(s["ve_pgmap"]), mem.r32(s["ve_draws"]); run(60e6)
    chk(mode() in want, f"{name}: deck screen {mode()}")
    chk(mem.r32(s["ve_pgmap"]) > a and mem.r32(s["ve_draws"]) > d, f"{name}: our page draws, box pictures replaced +{mem.r32(s['ve_pgmap']) - a}")
    return fb_png(m, f"{OUT}/page_{V}_{name}.png")


run(60e6)
key("Browse"); page("list", (2,))
for _ in range(5): key("Back", after=100e6)
page("root", (2,)); rot(1); key("RotaryPush"); a = page("artists", (2,)); rot(3); b = page("artists_scrolled", (2,)); chk(a != b, "the knob moves the list")
key("MenuUtility"); page("sort", (2,)); key("MenuUtility")
key("Browse", hold=500e6); page("search", (2,)); key("Browse"); key("Browse")
key("Taglist"); page("taglist", (3,)); key("Taglist")
key("Information"); page("info", (4,)); key("Information")
key("MenuUtility", hold=700e6); rot(4); page("utility", (6,)); key("MenuUtility"); run(60e6)
if mode() != 1: key("Back")
if mode() != 1: key("Browse")
run(100e6); d = mem.r32(s["ve_draws"]); run(60e6); fb_png(m, f"{OUT}/page_{V}_player.png")
chk(mode() == 1 and mem.r32(s["ve_draws"]) > d, f"back on the player screen ({mode()})")
key("MenuUtility"); chk(mode() == 1, "MENU over the player"); page("popup", (1,)); key("MenuUtility"); run(150e6)
a = mem.r32(s["ve_pgmap"]); run(60e6); chk(mem.r32(s["ve_pgmap"]) == a, "pop-up gone: player look again"); fb_png(m, f"{OUT}/page_{V}_player2.png")
lf = {x.split()[2].lstrip("_"): int(x.split()[0], 16) for x in open("build/lookfont/lf.syms")}
cnt = [mem.r32(lf["lf_calls"] + 4 * i) for i in range(3)]
chk(mem.r32(lf["lf_on"]) == 1 and cnt[0] > 500 and not mem.r32(lf["lf_bad"]), f"the look's letters: ours {cnt[0]}, the deck's {cnt[1]}, brackets dropped {cnt[2]}")
if "lf_log" in lf: print("   other codes (charset:code):", [f"{mem.r32(lf['lf_log'] + 4 * i) >> 16:x}:{mem.r32(lf['lf_log'] + 4 * i) & 0xFFFF:x}" for i in range(min(64, mem.r32(lf["lf_logn"])))])


# ---- the less usual screens
def touch(x, y, after=200e6):
    mem.dev.panel_frame = panl.build_frame(touch=(x, y)); run(14e6); mem.dev.panel_frame = panl.build_frame(); run(after)


key("Browse")
touch(48, 165); page("link", (2,))
touch(48, 103); page("rekordbox", (2,))
touch(48, 227); page("usb_again", (2,))
key("Back"); key("MenuUtility"); page("root_menu", (2,)); rot(1); key("RotaryPush"); page("root_menu_push", (2, 6)); key("MenuUtility")
if mode() == 2: key("Browse")
key("Taglist"); key("MenuUtility"); page("taglist_menu", (3,)); key("MenuUtility"); key("Taglist")
key("MenuUtility", hold=700e6); rot(5); key("RotaryPush"); page("utility_edit", (6,)); rot(1); page("utility_edit2", (6,)); key("Back", after=100e6)
if mode() == 6: key("MenuUtility")
if mode() != 2: key("Browse")
mem.dev.usb.unplug(); run(200e6); fb_png(m, f"{OUT}/page_{V}_pulled.png"); run(300e6); fb_png(m, f"{OUT}/page_{V}_pulled2.png")
chk(mem.r32(s["ve_wins"]) > 0, f"stick pulled while browsing: message in the look's colour ({mode()})")
mem.w32(s["ve_on"], 0); run(60e6); chk(mem.r32(lf["lf_on"]) == 0 and mem.r32(0x09D30304) == 0x08C2841C, "look off: the deck's own letters back"); mem.w32(s["ve_on"], 1); run(30e6)
chk(mem.r32(s["ve_bad"]) == 0, "screen data intact")
print("RESULT:", "PASS" if not bad else "FAIL " + "; ".join(bad))
