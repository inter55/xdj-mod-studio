#!/usr/bin/env python3
"""looks_switch_test.py -- UTILITY > SCREEN LOOK on the emulated deck, with the
deck reading XDJMODS/LOOKS.BIN from a mounted stick through its own file code.

Every look in turn, CLASSIC and back, a damaged file, no stick, a playing track.
A switched look must be byte for byte what the cable install puts there.
Pictures: screenshots/viewengine/looksw_*.png"""
import os, struct, subprocess, sys, tempfile
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0"); os.environ.setdefault("XDJ_USB_FAST", "1")
from emu.machine import Machine              # noqa: E402
from emu import panl                         # noqa: E402
from emu.usbdisk import open_disk            # noqa: E402
from emu.usbhost import MassStorage          # noqa: E402
from ghosttap_emu import fb_png              # noqa: E402
import emuinst, utility as U, viewengine_apply as A, looks_file, viewstyles, listview, lookfont   # noqa: E402,E401
LIB = os.environ.get("LIB", os.path.expanduser("~/Downloads/Rekordbox stuff"))
OUT = "screenshots/viewengine"
subprocess.run(["sh", "tools/viewengine/build.sh"], check=True, stdout=subprocess.DEVNULL)
root = tempfile.mkdtemp() + "/stick"
subprocess.run(["cp", "-Rc", LIB, root], check=True)          # APFS clone: no space, the library is only read
os.makedirs(root + "/XDJMODS", exist_ok=True)
FILE = root + "/XDJMODS/LOOKS.BIN"
NAMES = list(A.NAMES)
good = looks_file.build(NAMES)
at = struct.unpack_from("<I", good, 16 + 32 * NAMES.index("studio") + 16)[0]
hurt = bytearray(good); hurt[at + 5000] ^= 0x40                # "studio" is damaged
open(FILE, "wb").write(hurt)

DONE = os.environ.get("MACHINE")             # a deck with every mod on it (mock_install.py)
m = Machine.load(DONE or "cache/user_stick_mounted.pkl"); mem, dev, c = m.mem, m.mem.dev, m.cpu
bad = []


def chk(ok, t):
    print("  ok  " if ok else "  BAD ", t, flush=True)
    if not ok: bad.append(t)


def run(n, keys=()):
    dev.panel_frame = panl.build_frame(keys=list(keys)); c.run(limit=int(n))


def key(k, hold=12e6, after=25e6): run(hold, [k]); run(after)


def turn(n):
    for _ in range(abs(n)):
        mem.w16(panl.ROTARY_COUNTER, (mem.r16(panl.ROTARY_COUNTER) + (1 if n > 0 else -1)) & 0xFFFF); run(8e6)
    run(20e6)


def out():
    u = dev._usb(); u.unplug(); u.stick = dev.usb_disk = None; run(300e6)


def insert():
    out()
    u = dev._usb()
    dev.usb_disk = open_disk(root); u.stick = MassStorage(dev.usb_disk)
    for _ in range(12):
        run(250e6)
        if u.stick.addr: break
    run(500e6)


insert()
print('mount table', bytes(mem.r8(0x0A8BE6A8 + 3 * 0xA4 + i) for i in range(12)).hex(), 'addr', dev._usb().stick.addr)
if DONE:
    s, us = emuinst.syms(), U.build()[1]
else:
    s = emuinst.install(mem, "1500x")
    for i, x in enumerate(A.look_name("1500x")): mem.w8(s["ve_name"] + i, x)
    us = U.install(mem)
run(60e6)
name = lambda: bytes(mem.r8(s["ve_name"] + i) for i in range(16)).split(b"\0")[0].decode()      # noqa: E731
st = lambda: [mem.r32(us["ut_lst"] + 4 * i) for i in range(3)]        # noqa: E731
rec = us["ut_tab"] + (U.STOCK_N + U.ROWS.index("SCREEN LOOK")) * U.REC
pos = [0]


def utility():
    run(200e6, ["MenuUtility"]); run(60e6); turn(U.STOCK_N + U.NOURS + 2); turn(U.ROWS.index("SCREEN LOOK") - U.NOURS + 1)


def pick(want, after=400e6):
    cur = mem.r32(rec + 12)
    key("RotaryPush"); turn(want - cur); key("RotaryPush", after=after)


def exact(look):
    """the four unpacked screens == what the cable install writes"""
    for ad, b in ((s["ve_head"] + 0xD000, viewstyles.compile_view(look)[0]), (0x09AE0000, viewstyles.compile_view(look, True)[0]),
                  (0x09B40000, listview.compile_list(look)[0]), (lookfont.DATA, lookfont.build(look))):
        if bytes(mem.r8(ad + i) for i in range(len(b))) != b: return False
    return True


utility(); fb_png(m, f"{OUT}/looksw_0_row.png")
chk(mem.r32(rec + 8) & 0xFFFF == 8, f"the row lists CLASSIC + 7 looks ({mem.r32(rec + 8) & 0xFFFF})")
chk(mem.r32(rec + 12) == 1 + NAMES.index("1500x"), "it shows the look that is on")
for n in [x for x in NAMES if x not in ("1500x", "studio")] + ["1500x"]:
    d, t0 = mem.r32(s["ve_lz_done"]), mem.r32(A.SYSMS)
    pick(1 + NAMES.index(n))
    chk(name() == n and mem.r32(s["ve_on"]) == 1 and mem.r32(s["ve_lz_done"]) == d + 4, f"{n}: on ({st()})")
    chk(exact(n), f"{n}: same bytes as over the cable")
    fb_png(m, f"{OUT}/looksw_{n}.png")
pick(0); chk(mem.r32(s["ve_on"]) == 0, "CLASSIC: our screens off"); fb_png(m, f"{OUT}/looksw_classic.png")
r0 = st(); pick(1 + NAMES.index("1500x")); chk(mem.r32(s["ve_on"]) == 1 and st()[1] == r0[1] + 1, "back to the same look: read again like any other")
pick(1 + NAMES.index("studio")); fb_png(m, f"{OUT}/looksw_damaged.png")
chk(name() == "1500x" and mem.r32(s["ve_on"]) == 1 and st()[2] == 3 and exact("1500x"), f"damaged look refused, old look whole {st()}")
out()
pick(1 + NAMES.index("club")); fb_png(m, f"{OUT}/looksw_nostick.png")
chk(name() == "1500x" and mem.r32(s["ve_on"]) == 1 and mem.r32(s["ve_lz_bad"]) == 0, f"no stick: nothing changes {st()}")
open(FILE, "wb").write(good); insert()
key("MenuUtility", after=100e6)
t = mem.r32(A.SYSMS); key("Browse", after=200e6); chk(mem.r32(0x0BA371D4) == 2, "stick back in: BROWSE opens")
for i in range(5):                                             # into a list and load: the deck starts playing
    key("RotaryPush", after=300e6)
    if mem.r32(0x0BA371D4) == 1: break
run(1500e6)
p = lambda: mem.r32(0x0C0E6D18)                                # noqa: E731
a = p(); run(100e6); playing = p() != a
fb_png(m, f"{OUT}/looksw_loaded.png"); print("   track running:", playing, "screen", mem.r32(0x0BA371D4))
if not playing:
    key("PlayPause", after=300e6); a = p(); run(100e6); playing = p() != a
chk(playing, "a track is running")
utility(); pick(1 + NAMES.index("studio")); fb_png(m, f"{OUT}/looksw_playing.png")
chk(name() == "1500x" and mem.r32(s["ve_on"]) == 1, "refused while the track runs")
key("PlayPause", after=300e6); a = p(); run(100e6); chk(p() == a, "paused")
run(700e6); pick(1 + NAMES.index("studio"))
chk(name() == "studio" and mem.r32(s["ve_on"]) == 1 and exact("studio"), f"paused: studio on {st()}")
key("MenuUtility", after=200e6)
for _ in range(3):
    if mem.r32(0x0BA371D4) != 1: key("Browse" if mem.r32(0x0BA371D4) == 2 else "Back", after=150e6)
key("PlayPause", after=300e6); a, t = p(), mem.r32(A.SYSMS); run(200e6)
chk(p() != a, "plays on after the switch"); fb_png(m, f"{OUT}/looksw_player.png")
chk(mem.r32(s["ve_bad"]) == 0 and mem.r32(s["ve_lz_bad"]) == 0, "no damaged screen seen by the engine")
subprocess.run(["rm", "-rf", os.path.dirname(root)])
low = next(a for a in range(0x09A3E070, 0x09A40000, 4) if mem.r32(a))      # (the list of looks is below: ut.c lkm)
chk(low > 0x09A3E400, f"own stack: {0x09A40000 - low} bytes used of {0x09A40000 - 0x09A3E070}")
print("RESULT:", "PASS" if not bad else f"FAIL {bad}")
sys.exit(bool(bad))
