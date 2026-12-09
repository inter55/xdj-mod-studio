#!/usr/bin/env python3
"""viewtest_apply.py --survey | (install) | --revert -- VIEW TEST 1 on the
DECK: the big REMAIN time on the normal main screen redrawn in the view
modes' League Spartan font (tools/viewtest/vt.c; emulator PASS:
tools/viewtest_test.py). RAM only: switching the deck off = stock.

  --survey   READ-ONLY: the module's area (0x097C0000..) must read zero
  (none)     write the module (prev word = the live display-flush hook),
             LW self-test, then point the flush hook at it (one atomic LW)
  --revert   flush hook back to the value it chained

Safe to run with or without other mods installed: it chains in front of
whatever display-flush hook is live. Leave the time display on REMAIN.
"""
import os
import struct
import sys

sys.path.insert(0, "tools")
POOL = 0x08C92E20          # display-flush pool (stock 0x08E7D278)
OUT = "build/viewtest"


def syms(path):
    return {l.split()[2].lstrip("_"): int(l.split()[0], 16) for l in open(path)}


def main():
    arg = next((x for x in sys.argv[1:] if x in ("--survey", "--revert")), "")
    s = syms(f"{OUT}/vt.syms")
    base, end = s["vt_entry"], s["end"]
    img = open(f"{OUT}/vt.bin", "rb").read()
    ok_file = os.path.expanduser(f"~/.xdj700_viewtest_survey_ok.{base:08x}.{end:08x}")
    import hid
    from xdj700_usb_shell import PIONEER_VID, open_deck, drain
    from rgb_overview_apply import br, read_block, send

    def rd32(h, a):
        return struct.unpack("<I", bytes(br(h, a, 4)))[0]

    def lw(h, addr, val):
        q = f"{addr:x},{val:x}LW".encode() + b"\r\x00"
        h.write(q + b"\x00" * (26 - len(q)))
        drain(h, 0.5)

    if not arg and not os.path.exists(ok_file):
        sys.exit(f"REFUSED: run --survey first for {base:#x}")
    cands = [d for d in hid.enumerate()
             if d["vendor_id"] == PIONEER_VID and d["usage"] == 0x01]
    if len(cands) != 1:
        sys.exit(f"found {len(cands)} shell interface(s) - connect ONE deck")
    h = open_deck(PIONEER_VID, cands[0]["product_id"], 0x01)
    try:
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)
        fl = rd32(h, POOL)
        print(f"flush hook = {fl:#x} (ours {base:#x})")
        if arg == "--survey":
            blk = read_block(h, base, end - base)
            nz = [i for i, b in enumerate(blk) if b]
            if nz:
                sys.exit(f"SURVEY FAIL: {len(nz)} nonzero bytes, first at "
                         f"{base + nz[0]:#x} - nothing written")
            open(ok_file, "w").write("zero\n")
            print(f"SURVEY OK: {base:#x}..{end:#x} all zero")
            return 0
        if arg == "--revert":
            if fl != base:
                print("not first in the chain - nothing to do")
                return 0
            prev = rd32(h, s["vt_prev"])
            lw(h, POOL, prev)
            if rd32(h, POOL) != prev:
                sys.exit("FAIL: flush hook not restored - switch the deck off and on")
            print("RESULT: reverted (stock time digits back)")
            return 0
        if fl == base:
            print("RESULT: PASS (already armed)")
            return 0
        if not 0x08000000 <= fl < 0x10000000:
            sys.exit(f"FAIL: flush hook {fl:#x} looks wrong - nothing written")
        want = bytearray(img) + bytes(end - base - len(img))
        o = s["vt_prev"] - base
        want[o:o + 4] = struct.pack("<I", fl)
        live = list(range(base + o, base + o + 4))
        for k in ("vt_draws", "vt_last"):          # runtime counters (rerun after --revert)
            live += list(range(s[k], s[k] + 4))
        cur = read_block(h, base, len(want))
        bad = [i for i, (a, b) in enumerate(zip(cur, want)) if a != b and a and base + i not in live]
        if bad:
            sys.exit(f"FAIL: area +{bad[0]:#x} holds foreign data - nothing written")
        if bytes(cur) != bytes(want):
            import fastload
            left = fastload.install_region(h, base, bytes(want), fastload.SESSION_BUDGET,
                                           allow_live=live, cur=cur)
            if left:
                print(f"RESULT: PARTIAL ({left} B left) - run again")
                return 0
        scratch = s["vt_last"]
        for val in (0x12345678, 0):
            lw(h, scratch, val)
            if rd32(h, scratch) != val:
                sys.exit("FAIL: LW self-test - nothing armed (deck unchanged)")
        lw(h, POOL, base)
        if rd32(h, POOL) != base:
            lw(h, POOL, fl)
            sys.exit("FAIL: flush hook verify - restored")
        print("RESULT: PASS - load and play a track: the REMAIN time is now the "
              "new font. Undo: --revert, or switch the deck off")
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())
