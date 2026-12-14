#!/usr/bin/env python3
"""dircache_test.py -- EMULATOR: does a big stick overwrite our modules?

The firmware keeps a USB folder cache at 0x09709800..0x09729800 (64 pages of
2 KB, literals 0x08B63AFC = 0x09709804 / 0x08B63B00 = 0x20000). It fills from
the bottom, one page per 2 KB of folder listing read, so its top pages read
zero on a small stick and in a short session. 1.4 put the title-key module at
0x09728C00 = in the last two pages.

Inserting a stick CLEARS the whole cache (so any code in it is gone at once:
the 1.4 "freezes when I insert my USB" report), later folders fill it.

Here: real module on both hooks, a stick with one very large folder, open it,
scroll. PASS = the module's code is untouched and the deck still draws.

    tools/dircache_test.py            the current build
    TK_DIR=DIR tools/dircache_test.py another build (the 1.4 one must FAIL)
"""
import os
import sys
import tempfile

sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
os.environ.setdefault("XDJ_USB_FAST", "1")
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
from emu.usbdisk import open_disk        # noqa: E402
from emu.usbhost import MassStorage      # noqa: E402
from ghosttap_emu import fb_png          # noqa: E402

SNAP = os.environ.get("SNAP", os.path.expanduser(
    "~/Library/Application Support/XDJ Mod Studio/firmware/dspsound.pkl.gz"))
TK = os.environ.get("TK_DIR", "build/titlekey")
NFILES = int(os.environ.get("NFILES", "1200"))
CLO, CHI = 0x09709800, 0x09729800
FLUSH, TOUCH, ROT = 0x08C92E20, 0x08D5278C, 0x0B6C7B48


def syms():
    s = {}
    for ln in open(f"{TK}/tk.syms"):
        a, _, n = ln.split()
        s[n.lstrip("_")] = int(a, 16)
    return s


def big_stick(root):
    d = os.path.join(root, "Big Folder")
    os.makedirs(d)
    for i in range(NFILES):
        open(os.path.join(d, f"{i:04d} - Some Quite Long Artist Name - A Track "
                          f"Title Like Any Other (Extended Mix) {i:04d}.mp3"), "wb").close()


def main():
    m = Machine.load(SNAP)
    mem, dev, c = m.mem, m.mem.dev, m.cpu
    if dev.dspemu:
        dev.dspemu.ratio = 0.1
    s = syms()
    img = open(f"{TK}/tk.bin", "rb").read()
    base = s["tk_entry"]
    for i, x in enumerate(img):
        mem.w8(base + i, x)
    for a in range((base + len(img) + 3) & ~3, s["end"], 4):
        mem.w32(a, 0)
    mem.w32(s["tk_prev"], mem.r32(FLUSH)); mem.w32(FLUSH, base)
    mem.w32(s["tk_prev_touch"], mem.r32(TOUCH)); mem.w32(TOUCH, s["tk_touch_entry"])
    code_end = s["tk_prev_touch"]            # code + rodata, never written
    code = bytes(mem.r8(a) for a in range(base, code_end))
    print(f"module {base:#x}..{s['end']:#x}, cache {CLO:#x}..{CHI:#x}")

    def state():
        top = max((p for p in range(CLO, CHI, 0x800)
                   if any(mem.r32(a) for a in range(p + 4, p + 0x40, 4))), default=CLO)
        bad = sum(mem.r8(base + i) != b for i, b in enumerate(code))
        zero = all(mem.r8(a) == 0 for a in range(base, code_end))
        return (top - CLO) // 0x800 + 1, bad, zero

    ok = True
    with tempfile.TemporaryDirectory() as root:
        big_stick(root)
        u = dev._usb()
        disk = open_disk(root)
        dev.usb_disk = disk
        u.stick = MassStorage(disk)
        for _ in range(12):
            c.run(limit=250_000_000)
            if u.stick.addr:
                break
        c.run(limit=500_000_000)
        pages, bad, zero = state()
        n0 = mem.r32(0x0B704A80); c.run(limit=100_000_000)
        print(f"mounted {bool(u.stick.addr)}: module bytes wrong {bad} (all zero: {zero}), "
              f"clock +{mem.r32(0x0B704A80) - n0} ms", flush=True)
        if bad:                              # the insert alone killed it
            print("RESULT: FAIL (inserting the stick wiped the module)")
            return 1

        def key(k, n):
            dev.panel_frame = panl.build_frame(keys=[k]); c.run(limit=3_000_000)
            dev.panel_frame = panl.build_frame(); c.run(limit=n)
        key("DevUSB", 400_000_000)
        fb_png(m, "screenshots/dircache_1.png"); print("DevUSB", state(), flush=True)
        for i in range(3):
            key("RotaryPush", 600_000_000)
            fb_png(m, f"screenshots/dircache_{i + 2}.png")
            pages, bad, zero = state()
            print(f"push {i + 1}: cache pages {pages}/64, module bytes wrong {bad}, "
                  f"pc {c.pc:#x}", flush=True)
            if bad or pages >= 63:
                break
        for _ in range(int(os.environ.get("SCROLL", "0"))):
            mem.w16(ROT, (mem.r16(ROT) + 1) & 0xFFFF); c.run(limit=20_000_000)
        pages, bad, zero = state()
        ok &= bad == 0
        # still alive? the display flush must keep coming
        n0 = mem.r32(0x0B704A80)
        fb0 = bytes(mem.fb[0]) + bytes(mem.fb[1])
        r = c.run(limit=100_000_000)
        key("Browse", 200_000_000)
        alive = (bytes(mem.fb[0]) + bytes(mem.fb[1])) != fb0
        print(f"end: pages {pages}/64, module bytes wrong {bad}, run {r!r}, clock "
              f"+{mem.r32(0x0B704A80) - n0}, screen reacts {alive}")
        ok &= alive
        if pages < 63:
            print("NOTE: the cache never filled -- this run proves nothing"); ok = False
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
