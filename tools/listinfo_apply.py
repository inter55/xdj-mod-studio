#!/usr/bin/env python3
"""listinfo_apply.py --survey | (install) | --revert -- BPM + key next to every
track in the DECK's lists (tools/listinfo/, emulator PASS: tools/listinfo_test.py).
RAM only, power-cycle = stock.

  --survey   READ-ONLY: the module's area (0x09960000..) must read zero
  (none)     write the module (prev word = the live display hook), LW self-test,
             then arm: the database task's row call first (it only takes notes),
             then the display hook (atomic LW each)
  --revert   both back (the display hook only if we are still first)

Install it after every other screen mod except the look (5w).
"""
import os
import struct
import sys

sys.path.insert(0, "tools")
HOOK_FLUSH = 0x08C92E20
POOLS = ((0x08CE0E24, 0x08C248FA, "li_col"),)
OUT = "build/listinfo"
AREA = (0x09960000, 0x0996C000)        # + MY SET's rows (tools/trackfilter/myset.h)


def syms(path):
    out = {}
    for line in open(path):
        p = line.split()
        if len(p) == 3:
            out[p[2].lstrip("_")] = int(p[0], 16)
    return out


def known_flush():
    import titlekey_apply as TK
    flush, _ = TK.known_heads()
    try:
        flush.add(syms("build/titlekey/tk.syms")["tk_entry"])
    except (OSError, KeyError):
        pass
    return flush


def main():
    arg = next((x for x in sys.argv[1:] if x in ("--survey", "--revert")), "")
    s = syms(f"{OUT}/li.syms")
    base, end = s["li_entry"], s["end"]
    img = open(f"{OUT}/li.bin", "rb").read()
    if base < AREA[0] or end > AREA[1]:
        sys.exit(f"REFUSED: module {base:#x}..{end:#x} outside {AREA[0]:#x}..{AREA[1]:#x}")
    ok_file = os.path.expanduser(f"~/.xdj700_li_survey_ok.{base:08x}.{end:08x}")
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
        lt = rd32(h, HOOK_FLUSH)
        pv = [rd32(h, p) for p, _, _ in POOLS]
        print(f"display hook = {lt:#x}, row call = {pv[0]:#x} (ours {base:#x})")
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
            for (p, stock, name), cur in zip(POOLS, pv):
                if cur == s[name]:
                    lw(h, p, stock)
                    if rd32(h, p) != stock:
                        sys.exit(f"FAIL: pool {p:#x} not restored - power-cycle the deck")
                    done.append(f"{p:#x}")
            if lt == base:
                prev = rd32(h, s["li_prev"])
                lw(h, HOOK_FLUSH, prev)
                if rd32(h, HOOK_FLUSH) != prev:
                    sys.exit("FAIL: display hook not restored - power-cycle the deck")
                done.append("display")
            print(f"RESULT: reverted ({', '.join(done) or 'nothing was ours'})")
            return 0
        if lt == base and pv == [s[n] for _, _, n in POOLS]:
            print("RESULT: PASS (already armed)")
            return 0
        for (p, stock, name), cur in zip(POOLS, pv):
            if cur not in (stock, s[name]):
                sys.exit(f"FAIL: pool {p:#x} holds {cur:#x} (not stock) - nothing written")
        if lt != base and lt not in known_flush():
            sys.exit(f"FAIL: unknown display hook {lt:#x} - nothing written")
        want = bytearray(img) + bytes(end - base - len(img))
        cur = read_block(h, base, len(want))
        o = s["li_prev"] - base
        want[o:o + 4] = bytes(cur[o:o + 4]) if lt == base else struct.pack("<I", lt)
        live = set(range(base + o, base + o + 4))
        bad = [i for i, (a, b) in enumerate(zip(cur, want))
               if a != b and a and base + i not in live]
        if bad:
            sys.exit(f"FAIL: area +{bad[0]:#x} holds foreign data - nothing written")
        if bytes(cur) != bytes(want):
            import fastload
            left = fastload.install_region(h, base, bytes(want), fastload.SESSION_BUDGET,
                                           allow_live=sorted(live), cur=cur)
            if left:
                print(f"RESULT: PARTIAL ({left} B left) - run again")
                return 0
        scratch = s["li_drawn"]
        for val in (0x12345678, 0):
            lw(h, scratch, val)
            if rd32(h, scratch) != val:
                sys.exit("FAIL: LW self-test - nothing armed (deck unchanged)")
        for (p, stock, name), cur in zip(POOLS, pv):   # 1) takes notes only
            if cur != s[name]:
                lw(h, p, s[name])
                if rd32(h, p) != s[name]:
                    lw(h, p, stock)
                    sys.exit(f"FAIL: pool {p:#x} verify - restored")
        if lt != base:                       # 2) draws
            lw(h, HOOK_FLUSH, base)
            if rd32(h, HOOK_FLUSH) != base:
                lw(h, HOOK_FLUSH, lt)
                sys.exit("FAIL: display hook verify - restored")
        print("RESULT: PASS - the track lists show BPM and key")
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())
