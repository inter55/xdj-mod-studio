#!/usr/bin/env python3
"""mkfont_apply.py --survey | (install) | --revert -- the XDJ-1000MK2
system font on the DECK (tools/mkfont; emulator PASS: tools/mkfont.py emu).
RAM only, reboot = stock.

The font and its tables come from the user's own 1000MK2 firmware image
(MK2_IMG, see tools/mkfont.py); nothing of Pioneer's is shipped.

  --survey   READ-ONLY: the whole module area (code + font data) must read
             zero on THIS deck
  (no flag)  writes code + font + tables (resumable: run again until PASS),
             then the descriptors and the four arming words, each checked
             against the stock value first
  --revert   handlers, getter and descriptors back to stock
"""
import os
import struct
import sys

sys.path[:0] = [".", "tools"]
import mkfont as MF                                   # noqa: E402

ROM_DESC = 0x08E60710          # image copy of the descriptors (stock bytes)
MAGIC = 0x544E464D             # "MFNT"


def region(s):
    """(base, bytes): code + zeroed bss + font + tables + chain words."""
    blob = open(os.path.join(MF.ROOT, "build/mkfont/mf.bin"), "rb").read()
    font, tables = MF.mk2_data()
    base, end = s["mf_head"], (s["end"] + 3) & ~3
    want = bytearray(end - base)
    want[:len(blob)] = blob

    def put(a, b):
        want[a - base:a - base + len(b)] = b
    put(s["mf_font"], font)
    put(s["mf_tables"], tables)
    put(s["mf_prev_metrics"], struct.pack("<I", MF.STOCK_METRICS))
    put(s["mf_prev_glyph"], struct.pack("<I", MF.STOCK_GLYPH))
    put(s["mf_prev_getter"], struct.pack("<I", MF.STOCK_GETTER))
    return base, bytes(want)


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    s = MF.syms()
    base, want = region(s)
    import fastload
    if arg != "--revert":                 # 2026-12-13: its home IS that cache
        fastload.check_home(base, len(want))
    import hid
    from xdj700_usb_shell import PIONEER_VID, open_deck, drain
    from rgb_overview_apply import br, read_block, send

    def rd32(h, a):
        return struct.unpack("<I", bytes(br(h, a, 4)))[0]

    def lw(h, addr, val):
        q = f"{addr:x},{val:x}LW".encode() + b"\r\x00"
        h.write(q + b"\0" * (26 - len(q)))
        drain(h, 0.5)
        if rd32(h, addr) != val:
            sys.exit(f"FAIL: {addr:#x} did not take {val:#x} - REBOOT the deck")

    cands = [d for d in hid.enumerate()
             if d["vendor_id"] == PIONEER_VID and d["usage"] == 0x01]
    if len(cands) != 1:
        sys.exit(f"found {len(cands)} shell interface(s)")
    h = open_deck(PIONEER_VID, cands[0]["product_id"], 0x01)
    try:
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)
        if arg == "--survey":
            blk = read_block(h, base, len(want))
            nz = [i for i, b in enumerate(blk) if b]
            if nz and rd32(h, base) != MAGIC:
                sys.exit(f"SURVEY FAIL: {len(nz)} nonzero bytes, first at "
                         f"{base + nz[0]:#x} - the deck uses this memory")
            print(f"RESULT: PASS survey {base:#x}..{base + len(want):#x} "
                  + ("(our module already there)" if nz else "all zero"))
            return 0
        if arg == "--revert":
            if rd32(h, MF.REC_GLYPH) == s["mf_glyph"]:
                lw(h, MF.REC_GLYPH, MF.STOCK_GLYPH)
            if rd32(h, MF.REC_METRICS) == s["mf_metrics"]:
                lw(h, MF.REC_METRICS, MF.STOCK_METRICS)
            for a in (MF.GETTER_PTR, MF.GETTER_LIT):
                if rd32(h, a) == s["mf_getter"]:
                    lw(h, a, MF.STOCK_GETTER)
            stock = bytes(read_block(h, ROM_DESC, 16 * MF.NDESC))
            cur = bytes(read_block(h, MF.DESC, 16 * MF.NDESC))
            for k in range(0, len(stock), 4):
                if cur[k:k + 4] != stock[k:k + 4]:
                    lw(h, MF.DESC + k, struct.unpack_from("<I", stock, k)[0])
            print("RESULT: PASS reverted (stock 700 font; screens redraw on the next change)")
            return 0
        # ---- install
        for a, v in ((MF.REC_METRICS, (MF.STOCK_METRICS, s["mf_metrics"])),
                     (MF.REC_GLYPH, (MF.STOCK_GLYPH, s["mf_glyph"])),
                     (MF.GETTER_PTR, (MF.STOCK_GETTER, s["mf_getter"])),
                     (MF.GETTER_LIT, (MF.STOCK_GETTER, s["mf_getter"]))):
            cur = rd32(h, a)
            if cur not in v:
                sys.exit(f"REFUSED: {a:#x} = {cur:#x}, not stock {v[0]:#x} "
                         "(other firmware or another mod) - nothing written")
        if bytes(read_block(h, ROM_DESC, 16)) != bytes.fromhex("18180000000400000000000000000000"):
            sys.exit("REFUSED: descriptor table not the 1.15 layout - nothing written")
        cur = bytes(read_block(h, base, len(want)))
        live = range(s["mf_calls"], s["mf_calls"] + 16)     # runtime counters
        cmp_cur = bytearray(cur)
        for a in live:
            cmp_cur[a - base] = want[a - base]
        if bytes(cmp_cur) != want:
            foreign = [i for i, (a, b) in enumerate(zip(cur, want))
                       if a and a != b and base + i not in live]
            if foreign and rd32(h, base) != MAGIC:
                sys.exit(f"REFUSED: {base + foreign[0]:#x} holds the deck's own data - nothing written")
            import fastload
            left = fastload.install_region(h, base, want, fastload.SESSION_BUDGET,
                                           allow_live=live, cur=cur)
            if left:
                print(f"RESULT: PARTIAL ({left} B left) - run again")
                return 1
        # descriptors: Latin / Cyrillic sets -> handle 9, MK2 cell, anti-aliased
        desc = bytes(read_block(h, MF.DESC, 16 * MF.NDESC))
        for i in range(MF.NDESC):
            d = bytearray(desc[16 * i:16 * i + 16])
            if d[5] not in (4, 6):
                continue
            d[0] = d[1] = 0x1B
            d[6] = 1
            d[12:16] = struct.pack("<I", 9)
            for k in (0, 4, 12):
                if d[k:k + 4] != desc[16 * i + k:16 * i + k + 4]:
                    lw(h, MF.DESC + 16 * i + k, struct.unpack_from("<I", d, k)[0])
        # arming: getter first (only 2-bit text uses it), handlers last
        lw(h, MF.GETTER_PTR, s["mf_getter"])
        lw(h, MF.GETTER_LIT, s["mf_getter"])
        lw(h, MF.REC_METRICS, s["mf_metrics"])
        lw(h, MF.REC_GLYPH, s["mf_glyph"])
        print("RESULT: PASS - 1000MK2 font armed; text changes as each screen redraws "
              "(open BROWSE or UTILITY). --revert or a power-cycle = stock.")
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())
