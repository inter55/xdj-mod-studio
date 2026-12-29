#!/usr/bin/env python3
"""setrec_apply.py --survey | (install) [--on] | --revert -- the set recorder on the DECK
(tools/setrec/, emulator PASS: tools/setrec_test.py): writes what the decks do to
XDJMODS/SET.LOG on this deck's stick. RAM only, power-cycle = stock.

  --survey   READ-ONLY: the module's area (0x098A6000..) must read zero
  (none)     write the module, LW self-test, arm the panel hook, then the screen loop's
  --revert   both back (the panel hook only if we are still first)

After the UTILITY rows (5u: they use the same screen-loop word), after the set helpers
(5s), before the beat-jump retry (5j).
"""
import os
import struct
import sys

sys.path.insert(0, "tools")
HOOK_TOUCH, TICK, TICK0 = 0x08D5278C, 0x08D79160, 0x08DB5E6A
OUT = "build/setrec"


def syms(path):
    return {p[2].lstrip("_"): int(p[0], 16) for p in map(str.split, open(path)) if len(p) == 3}


def main():
    arg = next((x for x in sys.argv[1:] if x in ("--survey", "--revert")), "")
    s = syms(f"{OUT}/sr.syms")
    base, end, tick = s["sr_touch_entry"], s["end"], s["sr_tick_entry"]
    img = open(f"{OUT}/sr.bin", "rb").read()
    if base < 0x098A6000 or end > 0x098A8000:
        sys.exit(f"REFUSED: module {base:#x}..{end:#x} outside 0x098A6000..0x098A8000")
    ok_file = os.path.expanduser(f"~/.xdj700_sr_survey_ok.{base:08x}.{end:08x}")
    import titlekey_apply as TK
    ktouch = TK.known_heads()[1]
    try:
        ktouch.add(syms("build/titlekey/tk.syms")["tk_touch_entry"])
    except (OSError, KeyError):
        pass
    kt = {TICK0}
    try:
        kt.add(syms("build/utility/ut.syms")["ut_tick"])
    except (OSError, KeyError):
        pass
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
    cands = [d for d in hid.enumerate() if d["vendor_id"] == PIONEER_VID and d["usage"] == 0x01]
    if len(cands) != 1:
        sys.exit(f"found {len(cands)} shell interface(s)")
    h = open_deck(PIONEER_VID, cands[0]["product_id"], 0x01)
    try:
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)
        lt, lk = rd32(h, HOOK_TOUCH), rd32(h, TICK)
        print(f"panel hook = {lt:#x}, screen loop = {lk:#x} (ours {base:#x}/{tick:#x})")
        if arg == "--survey":
            blk = read_block(h, base, end - base)
            nz = [i for i, b in enumerate(blk) if b]
            if nz:
                sys.exit(f"SURVEY FAIL: {len(nz)} nonzero bytes, first at {base + nz[0]:#x} - nothing written")
            open(ok_file, "w").write("zero\n")
            print(f"SURVEY OK: {base:#x}..{end:#x} all zero")
            return 0
        if arg == "--revert":
            for pool, live, ent, prev in ((TICK, lk, tick, "sr_prev_tick"), (HOOK_TOUCH, lt, base, "sr_prev_touch")):
                if live == ent:
                    p = rd32(h, s[prev])
                    lw(h, pool, p)
                    if rd32(h, pool) != p:
                        sys.exit("FAIL: hook not restored - power-cycle the deck")
            print("RESULT: reverted")
            return 0
        if lt == base and lk == tick:
            print("RESULT: PASS (already armed)")
            return 0
        if lt != base and lt not in ktouch:
            sys.exit(f"FAIL: unknown panel hook {lt:#x} - nothing written")
        if lk != tick and lk not in kt:
            sys.exit(f"FAIL: unknown screen-loop word {lk:#x} - nothing written")
        want = bytearray(img) + bytes(end - base - len(img))
        cur = read_block(h, base, len(want))
        want[s["sr_on"] - base:s["sr_on"] - base + 4] = struct.pack("<I", int("--on" in sys.argv))
        live = []
        for name, val, ent in (("sr_prev_touch", lt, base), ("sr_prev_tick", lk, tick)):
            o = s[name] - base                          # one hook already ours: keep the chain word the deck holds
            want[o:o + 4] = bytes(cur[o:o + 4]) if val == ent else struct.pack("<I", val)
            live += range(base + o, base + o + 4)
        bad = [i for i, (a, b) in enumerate(zip(cur, want)) if a != b and a and base + i not in live]
        if bad:
            sys.exit(f"FAIL: area +{bad[0]:#x} holds foreign data - nothing written")
        if bytes(cur) != bytes(want):
            import fastload
            left = fastload.install_region(h, base, bytes(want), fastload.SESSION_BUDGET, allow_live=live, cur=cur)
            if left:
                print(f"RESULT: PARTIAL ({left} B left) - run again")
                return 0
        scratch = s["sr_worst"]
        for val in (0x12345678, 0):
            lw(h, scratch, val)
            if rd32(h, scratch) != val:
                sys.exit("FAIL: LW self-test - nothing armed (deck unchanged)")
        for pool, old, ent in ((HOOK_TOUCH, lt, base), (TICK, lk, tick)):
            if old != ent:
                lw(h, pool, ent)
                if rd32(h, pool) != ent:
                    lw(h, pool, old)
                    sys.exit("FAIL: hook verify - restored")
        print("RESULT: PASS - the set recorder is in, switched off (UTILITY > SET RECORDER)")
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())
