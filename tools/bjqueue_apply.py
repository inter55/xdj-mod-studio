#!/usr/bin/env python3
"""bjqueue_apply.py --survey | (install) | --revert -- beat-jump retry on the
DECK (tools/bjqueue/, GitHub #20; emulator PASS: tools/bjqueue.py emu).
RAM only, power-cycle = stock.

The deck drops a BEAT JUMP press when it has not read enough audio for the
jump yet (right after a big jump) or while the previous jump is still
travelling. The module queues such presses (max 4) and re-presses the pad's
key until the deck takes them; a 64 the deck has no room for becomes 2 x 32.

  --survey   READ-ONLY: the module's area (0x09792A00..) must read zero
  (none)     write the module (prev word = the live touch hook), LW self-test,
             then arm: touch hook first (alone it does nothing), then the two
             range-check pools inside the deck's jump handler (atomic LW each)
  --revert   pools back to stock, touch hook back (if we are still first)

Needs the PERFORM pads first. Install it after every other touch mod except
the screen look (5w), which chains in front of anything.
"""
import os
import struct
import sys

sys.path.insert(0, "tools")
HOOK_TOUCH = 0x08D5278C
POOLS = ((0x08D43440, 0x08D2E876, "bj_r0"), (0x08D43444, 0x08D2E856, "bj_r1"))
OUT = "build/bjqueue"
AREA = (0x09792A00, 0x09793000)


def syms(path):
    out = {}
    for line in open(path):
        p = line.split()
        if len(p) == 3:
            out[p[2].lstrip("_")] = int(p[0], 16)
    return out


def known_touch():
    import titlekey_apply as TK
    _, touch = TK.known_heads()
    try:
        touch.add(syms("build/titlekey/tk.syms")["tk_touch_entry"])
    except (OSError, KeyError):
        pass
    return touch


def main():
    arg = next((x for x in sys.argv[1:] if x in ("--survey", "--revert")), "")
    s = syms(f"{OUT}/bj.syms")
    base, end = s["bj_entry"], s["end"]
    img = open(f"{OUT}/bj.bin", "rb").read()
    if base < AREA[0] or end > AREA[1]:
        sys.exit(f"REFUSED: module {base:#x}..{end:#x} outside {AREA[0]:#x}..{AREA[1]:#x}")
    ok_file = os.path.expanduser(f"~/.xdj700_bj_survey_ok.{base:08x}.{end:08x}")
    import hid
    import perform_pads as PP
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
        lt = rd32(h, HOOK_TOUCH)
        pv = [rd32(h, p) for p, _, _ in POOLS]
        print(f"touch hook = {lt:#x}, range pools = {pv[0]:#x} {pv[1]:#x} (ours {base:#x})")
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
                prev = rd32(h, s["bj_prev"])
                lw(h, HOOK_TOUCH, prev)
                if rd32(h, HOOK_TOUCH) != prev:
                    sys.exit("FAIL: touch hook not restored - power-cycle the deck")
                done.append("touch")
            print(f"RESULT: reverted ({', '.join(done) or 'nothing was ours'})")
            return 0
        if lt == base and pv == [s[n] for _, _, n in POOLS]:
            print("RESULT: PASS (already armed)")
            return 0
        if rd32(h, PP.PC0) == 0:
            sys.exit("REFUSED: PERFORM pads not installed (install them first)")
        for (p, stock, name), cur in zip(POOLS, pv):
            if cur not in (stock, s[name]):
                sys.exit(f"FAIL: pool {p:#x} holds {cur:#x} (not stock) - nothing written")
        if lt != base and lt not in known_touch():
            sys.exit(f"FAIL: unknown touch hook {lt:#x} - nothing written")
        want = bytearray(img) + bytes(end - base - len(img))
        cur = read_block(h, base, len(want))
        o = s["bj_prev"] - base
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
        scratch = s["bj_retries"]
        for val in (0x12345678, 0):
            lw(h, scratch, val)
            if rd32(h, scratch) != val:
                sys.exit("FAIL: LW self-test - nothing armed (deck unchanged)")
        if lt != base:                       # 1) touch hook (idle until queued)
            lw(h, HOOK_TOUCH, base)
            if rd32(h, HOOK_TOUCH) != base:
                lw(h, HOOK_TOUCH, lt)
                sys.exit("FAIL: touch hook verify - restored")
        for (p, stock, name), cur in zip(POOLS, pv):   # 2) the handler's calls
            if cur != s[name]:
                lw(h, p, s[name])
                if rd32(h, p) != s[name]:
                    lw(h, p, stock)
                    sys.exit(f"FAIL: pool {p:#x} verify - restored")
        print("RESULT: PASS - quick BEAT JUMP taps now all land (a big one may "
              "land a moment later)")
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())
