#!/usr/bin/env python3
"""viewshot_apply.py --survey | (install) | --revert | --status

Puts the CDJ-3000 / CDJ-1500X view screen on the XDJ-700's main screen.
RAM only: nothing is flashed, and a power-cycle restores the stock screen.

  --survey    READ-ONLY: the cave 0x09960000..0x0996D000 must hold zero (or
              already hold this build); writes build/viewshot/survey_ok.*
  (no flag)   write the module in 32 KB sessions (run again until it says
              "written"); the next short session arms the display hook.
              --view 1500x (default) or 3000
  --revert    stop drawing and put the stock flush hook back (no reboot)
  --status    read-only: hook, mode, blits

The picture is a static layout/colour proof: its title, time and BPM are the
mock-up's data, not the loaded track's (that is the live-renderer step).
PERFORM, BROWSE, UTILITY and the home screen are left stock.
"""
import argparse
import os
import struct
import sys

sys.path[:0] = [".", "tools"]

VS_BASE = 0x09960000
VS_LIMIT = 0x0996D000
HOOK = 0x08C92E20
STOCK = 0x08E7D278
OUT = "build/viewshot"


def load(view):
    syms = {}
    for ln in open(f"{OUT}/vs_{view}.syms"):
        a, _, n = ln.split()
        syms[n.lstrip("_")] = int(a, 16)
    blob = bytearray(open(f"{OUT}/vs_{view}.bin", "rb").read())
    assert syms["vs_entry"] == VS_BASE, f"built for {syms['vs_entry']:#x}"
    assert syms["end"] <= VS_LIMIT, f"end {syms['end']:#x} past limit"
    assert len(blob) <= syms["end"] - VS_BASE, "bin/symbols disagree"
    return syms, blob


def open_shell():
    import hid
    from xdj700_usb_shell import PIONEER_VID, open_deck, drain
    from rgb_overview_apply import send
    cands = [d for d in hid.enumerate()
             if d["vendor_id"] == PIONEER_VID and d["usage"] == 0x01]
    if len(cands) != 1:
        sys.exit(f"found {len(cands)} Pioneer shell interface(s) - connect the "
                 "deck by USB (and pick USB CONNECTION on it) and try again")
    h = open_deck(PIONEER_VID, cands[0]["product_id"], 0x01)
    drain(h, 1.0)
    send(h, "$CDJ", 1.5)
    return h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--survey", action="store_true")
    ap.add_argument("--view", default="1500x", choices=("1500x", "3000"))
    ap.add_argument("--revert", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--fast", action="store_true",
                    help="one 64 KB session (zero-check + write; the loader "
                         "reads the whole window before writing), then a short "
                         "arm session - two opens instead of three")
    a = ap.parse_args()
    syms, blob = load(a.view)
    end = syms["end"]

    from rgb_overview_apply import br, read_block
    from fastload import arm_later, install_region, SESSION_BUDGET

    def rd32(h, x):
        return struct.unpack("<I", bytes(br(h, x, 4)))[0]

    def lw(h, addr, val):
        from xdj700_usb_shell import drain
        q = f"{addr:x},{val:x}LW".encode() + b"\r\x00"
        h.write(q + b"\x00" * (26 - len(q)))
        drain(h, 0.5)

    h = open_shell()
    try:
        if a.status:
            hook = rd32(h, HOOK)
            print(f"hook {hook:#x} "
                  f"({'OURS' if hook == syms['vs_entry'] else 'stock/other'}), "
                  f"mode {rd32(h, syms['vs_mode'])}, "
                  f"blits {rd32(h, syms['vs_draws'])}")
            return 0

        if a.revert:
            hook = rd32(h, HOOK)
            if hook != syms["vs_entry"]:
                print(f"RESULT: nothing to revert (hook {hook:#x})")
                return 0
            prev = rd32(h, syms["vs_prev"])
            lw(h, syms["vs_mode"], 0)          # stop drawing first
            lw(h, HOOK, prev)
            got = rd32(h, HOOK)
            if got != prev:
                sys.exit(f"FAIL: hook reads {got:#x}, wanted {prev:#x} - "
                         "power-cycle the deck")
            print(f"RESULT: PASS - view off, stock flush {prev:#x} restored")
            return 0

        serial = str(getattr(h, "serial", "") or "unknown")
        ok_file = os.path.expanduser(
            f"{OUT}/survey_ok.{serial}.{VS_BASE:08x}.{end:08x}")

        if a.survey:
            blk = read_block(h, VS_BASE, len(blob))
            bad = [i for i, b in enumerate(blk) if b and b != blob[i]]
            if bad:
                sys.exit(f"SURVEY FAIL: {VS_BASE + bad[0]:#x} holds "
                         f"{blk[bad[0]]:#04x}, not zero and not this build - "
                         "nothing written")
            if any(blk):
                print(f"SURVEY OK: cave already holds this build "
                      f"({VS_BASE:#x}..{end:#x})")
            else:
                os.makedirs(OUT, exist_ok=True)
                open(ok_file, "w").write("zero\n")
                print(f"SURVEY OK: {VS_BASE:#x}..{end:#x} all zero "
                      f"({end - VS_BASE:,} B)")
            return 0

        hook = rd32(h, HOOK)
        if hook == syms["vs_entry"]:
            print("RESULT: PASS (already armed; --revert turns it off)")
            return 0
        if not a.fast and not os.path.exists(ok_file):
            sys.exit(f"REFUSED: run --survey first ({VS_BASE:#x}..{end:#x})")

        off = syms["vs_prev"] - VS_BASE
        blob[off:off + 4] = struct.pack("<I", hook)
        for name, val in (("vs_mode", 1), ("vs_fb", 1)):
            o = syms[name] - VS_BASE
            blob[o:o + 4] = struct.pack("<I", val)

        # --fast: 64 KB window = the whole cave in one read-then-write
        # session (install_region reads every byte and refuses on foreign
        # data before writing anything, so the separate survey is redundant)
        left = install_region(h, VS_BASE, bytes(blob),
                              0x10000 if a.fast else SESSION_BUDGET)
        if left:
            print(f"wrote this session; {left} bytes left")
            print("RESULT: PARTIAL - run the same command again")
            return 0
        if arm_later():
            print("module complete - run the same command again to arm it")
            print("RESULT: PARTIAL - one more short session")
            return 0

        # arm: counters/mode first, self-test, hook word last (atomic switch)
        lw(h, syms["vs_prev"], hook)
        lw(h, syms["vs_mode"], 1)
        lw(h, syms["vs_fb"], 1)
        for val in (0x5A5A1234, 0):
            lw(h, syms["vs_draws"], val)
            if rd32(h, syms["vs_draws"]) != val:
                sys.exit("FAIL: LW self-test - nothing armed")
        lw(h, HOOK, syms["vs_entry"])
        if rd32(h, HOOK) != syms["vs_entry"]:
            sys.exit("FAIL: hook word not set - power-cycle the deck")
        print(f"RESULT: PASS - {a.view} view armed at {VS_BASE:#x}")
        print("Main screen with a track loaded/playing now shows the view; "
              "PERFORM/BROWSE stay stock. Power-cycle = stock.")
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())
