#!/usr/bin/env python3
"""titlekey_apply.py --survey | (install) | --revert -- shifted key in the
title bar + double-tap MASTER TEMPO -> PERFORM > KEY SHIFT on the DECK
(tools/titlekey/, emulator PASS: tools/titlekey_test.py and
tools/titlekey_dt_test.py). RAM only, power-cycle = stock.

  --survey   READ-ONLY: the module's area (0x0976F000..) must read zero
  (none)     write the module (prev words = the live flush and touch hooks),
             LW self-test, then point both hooks at it (touch first, flush
             last; each one atomic LW)
  --revert   both hooks back to the values they chained (only where we are
             still first in the chain)

Needs the PERFORM pads installed first: the module reads their key shift
state (RTKEY/RTMODE) and the tab-hidden bits, addresses baked in at build.
Install it after every other flush/touch mod (it chains in front of them).
"""
import glob
import os
import struct
import sys

sys.path.insert(0, "tools")
HOOK_FLUSH = 0x08C92E20
HOOK_TOUCH = 0x08D5278C
OUT = "build/titlekey"


def syms(path):
    out = {}
    for line in open(path):
        p = line.split()
        if len(p) == 3:
            out[p[2].lstrip("_")] = int(p[0], 16)
    return out


def known_heads():
    """Every flush / touch entry one of our modules can leave in the pools."""
    import perform_pads as PP
    (tp, tstock, tpads), (fp, fstock, fpads) = PP.hooks()
    flush, touch = {fstock, fpads}, {tstock, tpads}
    names_f = ("hc_entry", "pm_entry", "lt_flush", "tfx_flush_entry", "tfs_flush_entry", "db_entry", "as_entry")
    names_t = ("hc_tentry", "hp_touch_entry", "tfx_touch_entry", "tfs_touch_entry", "db_touch_entry", "as_touch_entry", "sr_touch_entry")
    for f in ("build/hotcue8/hc.syms", "build/phasemeter/pm.syms",
              "build/lighttext/lt.syms", "build/touchfx/tfx.syms",
              "build/hcpad/hp.syms", "build/trackfilter/tf.syms", "build/doubles/db.syms",
              "build/assist/as.syms", "build/setrec/sr.syms"):
        try:
            s = syms(f)
        except OSError:
            continue
        flush |= {s[n] for n in names_f if n in s}
        touch |= {s[n] for n in names_t if n in s}
    return flush, touch


def main():
    arg = next((x for x in sys.argv[1:] if x in ("--survey", "--revert")), "")
    s = syms(f"{OUT}/tk.syms")
    base, end = s["tk_entry"], s["end"]
    tentry = s["tk_touch_entry"]
    img = open(f"{OUT}/tk.bin", "rb").read()
    if base < 0x0976F000 or end > 0x0976FC00:
        sys.exit(f"REFUSED: module {base:#x}..{end:#x} outside 0x0976F000..0x0976FC00")
    ok_file = os.path.expanduser(f"~/.xdj700_tk_survey_ok.{base:08x}.{end:08x}")
    kflush, ktouch = known_heads()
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
                prev = rd32(h, s["tk_prev_touch"])
                lw(h, HOOK_TOUCH, prev)
                if rd32(h, HOOK_TOUCH) != prev:
                    sys.exit("FAIL: touch hook not restored - power-cycle the deck")
                done.append("touch")
            if lf == base:
                prev = rd32(h, s["tk_prev"])
                lw(h, HOOK_FLUSH, prev)
                if rd32(h, HOOK_FLUSH) != prev:
                    sys.exit("FAIL: flush hook not restored - power-cycle the deck")
                done.append("flush")
            print(f"RESULT: reverted ({', '.join(done) or 'nothing was ours first'})")
            return 0
        if lf == base and lt == tentry:
            print("RESULT: PASS (already armed)")
            return 0
        if rd32(h, PP.PC0) == 0:
            sys.exit("REFUSED: PERFORM pads not installed (install them first)")
        if lf != base and lf not in kflush:
            sys.exit(f"FAIL: unknown flush hook {lf:#x} - nothing written")
        if lt != tentry and lt not in ktouch:
            sys.exit(f"FAIL: unknown touch hook {lt:#x} - nothing written")
        want = bytearray(img) + bytes(end - base - len(img))
        cur = read_block(h, base, len(want))
        live = []
        for name, val in (("tk_prev", lf), ("tk_prev_touch", lt)):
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
        scratch = s["tk_draws"]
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
        print("RESULT: PASS - shift the key: the title bar shows the new key "
              "(+n); tap MASTER TEMPO twice quickly for the KEY SHIFT tab")
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())
