#!/usr/bin/env python3
"""doubles_apply.py --survey | (install) | --revert -- instant doubles on the
DECK (tools/doubles/, emulator PASS: tools/doubles_test.py): hold SYNC for a
second and this deck loads the linked deck's track and runs along with it.
RAM only, power-cycle = stock.

  --survey   READ-ONLY: the module's area (0x0995C000..) must read zero
  (none)     write the module (prev words = the live hooks), LW self-test, arm
             touch, then display hook (atomic LW each)
  --revert   both hooks back (if we are still first)

After the title key (5y), before the beat-jump retry (5j).
"""
import os
import struct
import sys

sys.path.insert(0, "tools")
HOOK_FLUSH = 0x08C92E20
HOOK_TOUCH = 0x08D5278C
OUT = "build/doubles"


def syms(path):
    out = {}
    for line in open(path):
        p = line.split()
        if len(p) == 3:
            out[p[2].lstrip("_")] = int(p[0], 16)
    return out


def known_heads():
    import titlekey_apply as TK
    flush, touch = TK.known_heads()
    try:
        t = syms("build/titlekey/tk.syms")
        flush.add(t["tk_entry"]); touch.add(t["tk_touch_entry"])
    except (OSError, KeyError):
        pass
    return flush, touch


def main():
    arg = next((x for x in sys.argv[1:] if x in ("--survey", "--revert")), "")
    s = syms(f"{OUT}/db.syms")
    base, end = s["db_entry"], s["end"]
    tentry = s["db_touch_entry"]
    img = open(f"{OUT}/db.bin", "rb").read()
    if base < 0x0995C000 or end > 0x09960000:
        sys.exit(f"REFUSED: module {base:#x}..{end:#x} outside 0x0995C000..0x09960000")
    ok_file = os.path.expanduser(f"~/.xdj700_db_survey_ok.{base:08x}.{end:08x}")
    kflush, ktouch = known_heads()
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
        sys.exit(f"found {len(cands)} shell interface(s)")
    h = open_deck(PIONEER_VID, cands[0]["product_id"], 0x01)
    try:
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)
        lf, lt = rd32(h, HOOK_FLUSH), rd32(h, HOOK_TOUCH)
        print(f"flush hook = {lf:#x}, touch hook = {lt:#x} (ours {base:#x}/{tentry:#x})")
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
            done = []
            if lt == tentry:
                prev = rd32(h, s["db_prev_touch"])
                lw(h, HOOK_TOUCH, prev)
                if rd32(h, HOOK_TOUCH) != prev:
                    sys.exit("FAIL: touch hook not restored - power-cycle the deck")
                done.append("touch")
            if lf == base:
                prev = rd32(h, s["db_prev"])
                lw(h, HOOK_FLUSH, prev)
                if rd32(h, HOOK_FLUSH) != prev:
                    sys.exit("FAIL: flush hook not restored - power-cycle the deck")
                done.append("flush")
            print(f"RESULT: reverted ({', '.join(done) or 'nothing was ours first'})")
            return 0
        if lf == base and lt == tentry:
            print("RESULT: PASS (already armed)")
            return 0
        if lf != base and lf not in kflush:
            sys.exit(f"FAIL: unknown flush hook {lf:#x} - nothing written")
        if lt != tentry and lt not in ktouch:
            sys.exit(f"FAIL: unknown touch hook {lt:#x} - nothing written")
        want = bytearray(img) + bytes(end - base - len(img))
        cur = read_block(h, base, len(want))
        live = []
        for name, val in (("db_prev", lf), ("db_prev_touch", lt)):
            o = s[name] - base
            # one hook already ours: keep the chain word the deck holds
            want[o:o + 4] = (bytes(cur[o:o + 4]) if val in (base, tentry)
                             else struct.pack("<I", val))
            live += range(base + o, base + o + 4)
        bad = [i for i, (a, b) in enumerate(zip(cur, want))
               if a != b and a and base + i not in live]
        if bad:
            sys.exit(f"FAIL: area +{bad[0]:#x} holds foreign data - nothing written")
        if bytes(cur) != bytes(want):
            import fastload
            left = fastload.install_region(h, base, bytes(want), fastload.SESSION_BUDGET,
                                           allow_live=live, cur=cur)
            if left:
                print(f"RESULT: PARTIAL ({left} B left) - run again")
                return 0
        scratch = s["db_err"]
        for val in (0x12345678, 0):
            lw(h, scratch, val)
            if rd32(h, scratch) != val:
                sys.exit("FAIL: LW self-test - nothing armed (deck unchanged)")
        if lt != tentry:
            lw(h, HOOK_TOUCH, tentry)
            if rd32(h, HOOK_TOUCH) != tentry:
                lw(h, HOOK_TOUCH, lt)
                sys.exit("FAIL: touch hook verify - restored")
        if lf != base:
            lw(h, HOOK_FLUSH, base)
            if rd32(h, HOOK_FLUSH) != base:
                lw(h, HOOK_FLUSH, lf)
                sys.exit("FAIL: flush hook verify - restored")
        print("RESULT: PASS - hold SYNC for a second while the other deck plays")
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())
