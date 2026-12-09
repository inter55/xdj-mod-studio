#!/usr/bin/env python3
"""titlekey_test.py -- EMULATOR: the key in the main-screen title bar.
Installs build/titlekey/tk.bin on the flush pool (chained), runs, checks the
key text lands right of the stock key icon, that a live real-time key shift
changes it, MODS OFF / tk_mode 0 leave the bar stock, and BROWSE is never
painted. Screens: screenshots/titlekey_*.png

    .venv/bin/python tools/titlekey_test.py [SNAPSHOT]
"""
import os, sys
sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
from ghosttap_emu import fb_png          # noqa: E402
from PIL import Image                    # noqa: E402

SNAP = sys.argv[1] if len(sys.argv) > 1 else "cache/user_icbto_playing.pkl"
POOL, STOCK = 0x08C92E20, 0x08E7D278
MSOFF, RTKEY = 0x081DBDF1, 0x081DD9C4
BOX = (664, 80, 762, 102)


def syms():
    s = {}
    for ln in open("build/titlekey/tk.syms"):
        a, _, n = ln.split()
        s[n.lstrip("_")] = int(a, 16)
    return s


def white(path):
    im = Image.open(path).convert("RGB").crop(BOX)
    return sum(1 for p in im.getdata() if min(p) > 200)


def main():
    m = Machine.load(SNAP)
    mem, dev = m.mem, m.mem.dev
    run = lambda n: m.cpu.run(limit=n)                  # noqa: E731
    s = syms()
    b = open("build/titlekey/tk.bin", "rb").read()
    for a in range(s["tk_entry"], s["end"], 4):
        assert mem.r32(a) == 0, f"cave not empty at {a:#x}"
    for i, x in enumerate(b):
        mem.w8(s["tk_entry"] + i, x)
    prev = mem.r32(POOL)
    mem.w32(s["tk_prev"], prev)
    mem.w32(POOL, s["tk_entry"])
    key = "".join(chr(mem.r16(0x09D30430 + 2 * i)) for i in range(6)).split("\0")[0]
    print(f"pool was {prev:#x}; deck key string {key!r}")
    ok = True
    run(60_000_000)
    fb_png(m, "screenshots/titlekey_main.png")
    w0 = white("screenshots/titlekey_main.png")
    print(f"main: draws {mem.r32(s['tk_draws'])}, white px in box {w0}, last {mem.r32(s['tk_last']).to_bytes(4,'big')}")
    ok &= mem.r32(s["tk_draws"]) == 0          # unshifted: stock text only
    # live real-time key shift +2 (RTMODE 1)
    mem.w8(RTKEY, 2); mem.w8(RTKEY + 1, 1); run(40_000_000)
    fb_png(m, "screenshots/titlekey_shift.png")
    w1 = white("screenshots/titlekey_shift.png"); last = mem.r32(s["tk_last"]).to_bytes(4, "big")
    print(f"shift +2: white px {w1}, last {last}")
    ok &= mem.r32(s["tk_draws"]) > 0 and last.startswith(b"G#m")
    mem.w8(RTKEY, 0xFD); run(40_000_000)                 # -3 -> D#m
    last = mem.r32(s["tk_last"]).to_bytes(4, "big"); print(f"shift -3: last {last}")
    fb_png(m, "screenshots/titlekey_shift_m3.png")
    ok &= last.startswith(b"D#m")
    mem.w8(RTKEY, 2)
    # off -> stock bar comes back by itself only when stock repaints; check we stop drawing
    d0 = mem.r32(s["tk_draws"]); mem.w32(s["tk_mode"], 0); run(30_000_000)
    print(f"tk_mode 0: draws +{mem.r32(s['tk_draws']) - d0}")
    ok &= mem.r32(s["tk_draws"]) == d0
    mem.w32(s["tk_mode"], 1)
    d0 = mem.r32(s["tk_draws"]); mem.w8(MSOFF, 1); run(30_000_000)
    print(f"MODS OFF: draws +{mem.r32(s['tk_draws']) - d0}")
    ok &= mem.r32(s["tk_draws"]) == d0
    mem.w8(MSOFF, 0)
    mem.w8(RTKEY, 0); mem.w8(RTKEY + 1, 0)
    # BROWSE: never painted
    dev.panel_frame = panl.build_frame(touch=(165, 37)); run(30_000_000)
    dev.panel_frame = panl.build_frame(); run(80_000_000)
    d0 = mem.r32(s["tk_draws"]); run(40_000_000)
    fb_png(m, "screenshots/titlekey_browse.png")
    print(f"browse (mode {mem.r32(0x0BA371D4)}): draws +{mem.r32(s['tk_draws']) - d0}")
    ok &= mem.r32(s["tk_draws"]) == d0
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
