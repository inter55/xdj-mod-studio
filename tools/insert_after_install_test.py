#!/usr/bin/env python3
"""insert_after_install_test.py MACHINE.pkl -- EMULATOR release gate.

What a cable user does after an install: the mods went in with NO stick; now
a stick is inserted, a big folder is opened, the stick is pulled and inserted
again. v1.4 froze at the first insert (its title-key module sat in the
firmware's USB folder cache) and no gate did this. MACHINE = the snapshot
tools/mock/mock_install.py leaves (MOCK_OUT_DIR=DIR -> DIR/after_install.pkl).
PASS = the deck's 1 ms clock keeps running, BROWSE answers, and no byte of any
installed module's code changed.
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
from dircache_test import big_stick, CLO, CHI  # noqa: E402

MS = 0x0B704A80
MODS = [("titlekey/tk", "tk_prev_touch"), ("hotcue8/hc", None), ("phasemeter/pm", None),
        ("stems/sm", None), ("touchfx/tfx", None), ("trackfilter/tf", None),
        ("utility/ut", None), ("hcpad/hp", None)]


def text(elf):
    """(addr, bytes) of the executable part of a module, from its ELF"""
    import struct
    b = open(elf, "rb").read()
    off, = struct.unpack_from("<I", b, 32)
    n, = struct.unpack_from("<H", b, 48)
    out = []
    for i in range(n):
        _, typ, fl, ad, o, sz = struct.unpack_from("<6I", b, off + 40 * i)
        if typ == 1 and fl & 4 and sz:
            out.append((ad, b[o:o + sz]))
    return out


def main():
    m = Machine.load(sys.argv[1])
    mem, dev, c = m.mem, m.mem.dev, m.cpu
    if dev.dspemu:
        dev.dspemu.ratio = 0.1
    code = []
    for mod, _ in MODS:
        for a, b in text(f"build/{mod}.elf"):
            live = bytes(mem.r8(a + i) for i in range(len(b)))
            same = sum(x == y for x, y in zip(live, b))
            if same > len(b) * 9 // 10:
                code.append((mod, a, live))
    print("modules found in RAM:", ", ".join(x[0] for x in code))
    ok = len(code) >= 6

    def check(what):
        nonlocal ok
        t0 = mem.r32(MS)
        c.run(limit=100_000_000)
        dt = mem.r32(MS) - t0
        bad = [(n, hex(a)) for n, a, b in code
               if bytes(mem.r8(a + i) for i in range(len(b))) != b]
        pages = sum(any(mem.r32(a) for a in range(p + 4, p + 0x40, 4))
                    for p in range(CLO, CHI, 0x800))
        good = dt > 100 and not bad
        ok &= good
        print(f"{what}: clock +{dt} ms, modules changed {bad or 'none'}, "
              f"folder cache {pages}/64 -> {'ok' if good else 'FAIL'}", flush=True)
        return good

    def key(k, n):
        dev.panel_frame = panl.build_frame(keys=[k]); c.run(limit=3_000_000)
        dev.panel_frame = panl.build_frame(); c.run(limit=n)

    def insert(root):
        u = dev._usb()
        dev.usb_disk = open_disk(root)
        u.stick = MassStorage(dev.usb_disk)
        for _ in range(12):
            c.run(limit=250_000_000)
            if u.stick.addr:
                break
        c.run(limit=500_000_000)
        return u

    check("installed, no stick")
    with tempfile.TemporaryDirectory() as root:
        big_stick(root)
        u = insert(root)
        if check("stick inserted"):
            key("DevUSB", 400_000_000)
            key("RotaryPush", 600_000_000)
            check("big folder open")
            fb_png(m, "screenshots/insert_after_install.png")
            u.unplug()
            c.run(limit=300_000_000)
            check("stick out")
            insert(root)
            check("stick inserted again")
            a = bytes(mem.fb[0]) + bytes(mem.fb[1])
            key("Browse", 300_000_000)
            r = (bytes(mem.fb[0]) + bytes(mem.fb[1])) != a
            print("BROWSE changes the screen:", r)
            ok &= r
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
