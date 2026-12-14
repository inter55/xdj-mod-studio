#!/usr/bin/env python3
"""artguard.py -- keep the deck's picture decoder out of our modules.

The stock JPEG decoder (0x08BD52CA, sole caller JpegMgrTask) unpacks a cover
into fixed memory: brightness from 0x09833F30 (width x height bytes, room for
1600x800), colour from 0x0996C730, and for anything but 80x80 a scaled copy
from 0x09AA4F40. Stems, TOUCH FX, theme maps, LINK colours, the USB-stick
loader, centre colours, TRACK FILTER and FLAC all live inside that range.
rekordbox covers are 80x80 and end at 0x09835830 / 0x0996E030 -- before any of
them. But highlighting an un-exported file with a bigger embedded cover
(500x500 is typical) wrote straight over the modules = frozen deck. Surveys
missed it: the memory reads zero until such a cover is shown.

Fix: the decoder's own argument check (null pointer / zero size -> "no
picture", the grey disc) now also refuses covers wider or higher than 80, and 4:2:2 ones.
Ten halfwords changed in place, no cave. rekordbox covers are unchanged.

    artguard.py [--revert]     deck (one shell session, fail-stop, read back)
"""
import sys
sys.path[:0] = [".", "tools"]

SITES = [  # (address, stock, new, what)
    (0x08BD52DA, 0xE200, 0xE250, "mov #80,r2"),
    (0x08BD52DE, 0x3420, 0x4515, "cmp/pl r5       width > 0"),
    (0x08BD52E4, 0x8F02, 0x8D02, "bt/s"),
    (0x08BD52EC, 0x2CC8, 0x32C3, "cmp/ge r12,r2   80 >= width"),
    (0x08BD52EE, 0x8B01, 0x8901, "bt"),
    (0x08BD52F4, 0x2BB8, 0x32B3, "cmp/ge r11,r2   80 >= height"),
    (0x08BD52F6, 0x8B01, 0x8901, "bt"),
    (0x08BD52FC, 0x3A20, 0x4B15, "cmp/pl r11      height > 0"),
    (0x08BD52FE, 0x8B01, 0x8901, "bt"),
    # 4:2:2 pictures are unpacked with double-width rows: 80x80 would reach
    # 0x09837130, 4 KB into the stems module. rekordbox writes 4:2:0 (464 of
    # 464 covers checked); anything else in 4:2:2 is refused here.
    (0x08BD53F2, 0xA037, 0xA0F7, "bra 0x08BD55E4  4:2:2 -> no picture"),
]
# what the decoder can touch once this is in (80x80, colour at most 2 B/px)
USED = ((0x09833F30, 0x09835830), (0x0996C730, 0x0996F930))


def install(mem, revert=False):
    for a, o, n, _ in SITES:
        assert mem.r16(a) in (o, n), f"{a:#x} = {mem.r16(a):#06x}: not stock/ours"
    for a, o, n, _ in SITES:
        mem.w16(a, o if revert else n)


def installed(mem):
    return all(mem.r16(a) == n for a, _, n, _ in SITES)


def deck(revert=False):
    import hid
    from xdj700_usb_shell import PIONEER_VID, open_deck, drain
    from rgb_overview_apply import send, read_block
    c = [d for d in hid.enumerate() if d["vendor_id"] == PIONEER_VID and d["usage"] == 1]
    if not c:
        sys.exit("no deck on USB")
    h = open_deck(PIONEER_VID, c[0]["product_id"], 1)
    lo, hi = SITES[0][0], SITES[-1][0] + 2
    try:
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)

        def live():
            b = read_block(h, lo & ~3, hi - (lo & ~3))
            return {a: b[a - (lo & ~3)] | b[a - (lo & ~3) + 1] << 8 for a, *_ in SITES}
        v = live()
        for a, o, n, _ in SITES:
            if v[a] not in (o, n):
                sys.exit(f"FAIL: {a:#x} = {v[a]:#06x}, expected {o:#06x} (other firmware?)")
        for a, o, n, _ in SITES:
            w = o if revert else n
            if v[a] != w:
                send(h, f"{a:x},{w:x}WW", 0.3)
        v = live()
        bad = [hex(a) for a, o, n, _ in SITES if v[a] != (o if revert else n)]
        if bad:
            sys.exit(f"FAIL: read-back differs at {bad}")
        print("RESULT: PASS", "(stock picture decoder)" if revert else
              "(covers bigger than 80x80 show the grey disc)")
    finally:
        h.close()


if __name__ == "__main__":
    deck("--revert" in sys.argv)
