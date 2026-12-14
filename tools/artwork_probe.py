#!/usr/bin/env python3
"""artwork_probe.py -- when does the deck decode album art, and how big?

The picture decoder 0x08BD52CA (called by JpegMgrTask through the pool word
0x08CD8908) writes into fixed memory: brightness from 0x09833F30 (w x h
bytes, room 0x138800), colour from 0x0996C730. Modules live in that range.
This logs every call (arguments + the picture's size read from its JPEG
header) while browsing and loading. The emulator has no JPEG hardware, so it
shows WHEN and WITH WHAT the deck decodes, not the writes themselves.
"""
import os, struct, sys
sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_USB_FAST", "1")
from emu.machine import Machine
from emu import panl
from ghosttap_emu import fb_png

POOL, DEC, CAVE, LOG = 0x08CD8908, 0x08BD52CA, 0x0976FC00, 0x0976FD00
m = Machine.load(os.environ.get("SNAP", "cache/user_stick_mounted.pkl"))
mem, dev = m.mem, m.mem.dev
if os.environ.get("STICK"):                 # swap in another stick folder first
    from emu.usbdisk import open_disk
    from emu.usbhost import MassStorage
    u = dev._usb()
    assert u.stick is None, "STICK= needs a snapshot without a stick (SNAP=)"
    dev.usb_disk = open_disk(os.environ["STICK"]); u.stick = MassStorage(dev.usb_disk)
    for _ in range(12): m.cpu.run(limit=200_000_000)
disk = dev.usb_disk
assert mem.r32(POOL) == DEC, hex(mem.r32(POOL))
# mov.l log,r0; mov.l @r0,r1; mov r1,r2; add #1,r2; mov.l r2,@r0; mov #15,r2;
# and r2,r1; shll2 x2; add #16 ; add r0,r1; mov.l r4..r7,@(0..12,r1); mov.l dec,r0; jmp @r0; nop
code = [0xD008, 0x6102, 0x6213, 0x7201, 0x2022, 0xE20F, 0x2129, 0x4108, 0x4108,
        0x310C, 0x1144, 0x1155, 0x1166, 0x1177, 0xD002, 0x402B, 0x0009, 0x0009]
mem.load(CAVE, struct.pack("<%dH" % len(code), *code) + struct.pack("<2I", LOG, DEC)) \
    if hasattr(mem, "load") else [mem.w8(CAVE + i, c) for i, c in enumerate(
        struct.pack("<%dH" % len(code), *code) + struct.pack("<2I", LOG, DEC))]
mem.w32(POOL, CAVE)
seen = 0
nacc = len(disk.access)


def jpg(a, n):
    d = bytes(mem.r8(a + i) for i in range(min(n, 4096)))
    i = 2
    while d[:2] == b"\xff\xd8" and i + 9 < len(d) and d[i] == 0xFF:
        if d[i + 1] in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">2H", d[i + 5:i + 9]); return w, h
        i += 2 + struct.unpack(">H", d[i + 2:i + 4])[0]
    return d[:4].hex()


def report(what):
    global seen, nacc
    n = mem.r32(LOG)
    for k in range(seen, n):
        a = [mem.r32(LOG + 16 + (k & 15) * 16 + 4 * j) for j in range(4)]
        src = a[0] if 0x08000000 <= (a[0] & 0x1FFFFFFF) < 0x10000000 else 0
        print("   DECODE", [hex(x) for x in a], "picture", jpg(src, 4096) if src else "?", flush=True)
    seen = n
    files = []
    for p, o in list(disk.access)[nacc:]:
        s = str(p)
        if "rtwork" in s.lower() and s not in files: files.append(s)
    nacc = len(disk.access)
    print(f"{what}: decodes so far {n}; artwork files {[f[-40:] for f in files]}", flush=True)
    fb_png(m, f"screenshots/artwork_{what}.png")


def key(k, n=120e6):
    dev.panel_frame = panl.build_frame(keys=[k]); m.cpu.run(limit=3_000_000)
    dev.panel_frame = panl.build_frame(); m.cpu.run(limit=int(n))


def rot(d, n=40e6):
    mem.w16(panl.ROTARY_COUNTER, (mem.r16(panl.ROTARY_COUNTER) + d) & 0xFFFF)
    m.cpu.run(limit=int(n))


i = 0
for st in (os.environ.get("NAV") or "DevUSB,push,push,push,rot1,rot1,push,wait").split(","):
    i += 1
    if st.startswith("rot"): rot(int(st[3:]))
    elif st == "wait": m.cpu.run(limit=400_000_000)
    else: key({"push": "RotaryPush"}.get(st, st))
    report(f"{i:02d}_{st}")
