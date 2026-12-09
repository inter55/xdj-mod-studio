#!/usr/bin/env python3
"""view_probe.py -- READ-ONLY: find where the deck keeps the numbers the CDJ
screens must show (tempo %, tempo range, track number, player number).

The CDJ screens read tempo from 0x0B6C3ED0, which did not move on the deck
(2026-12-08), and show the deck's own range / track / player pictures
stretched. One snapshot per state, then an offline diff:

    view_probe.py snap base      # track loaded, paused, tempo fader where it is
    view_probe.py snap fader     # move the tempo fader a good way down
    view_probe.py snap range     # change the tempo range (e.g. 6 -> 10)
    view_probe.py snap track     # load the NEXT track in the folder
    view_probe.py diff           # offline: candidate words per change

Each snap = one shell session (two reads ~3 s apart; words that change on
their own are dropped). Writes nothing to the deck.
Files: docs/deck_logs/viewprobe_<state>.bin.
"""
import os
import struct
import sys
import time

sys.path[:0] = [".", "tools"]
REGIONS = [(0x0B6C2C00, 0x0B6C4600),     # player state (tempo, MT, rate)
           (0x09D24340, 0x09D24900),     # player context
           (0x0C0E6B00, 0x0C0E6E00),     # player struct (position, beats)
           (0x0BA37000, 0x0BA37400),     # UI state (MODEW 0x0BA371D4)
           (0x0BA3C000, 0x0BA3C100),     # loaded track block
           (0x0C0CCB00, 0x0C0CCC00)]     # button lights
OUT = os.path.join("docs", "deck_logs")
STATES = ("base", "fader", "range", "track")


def snap(state):
    import hid
    import fastload
    from xdj700_usb_shell import PIONEER_VID, open_deck, drain
    from rgb_overview_apply import send
    c = [d for d in hid.enumerate()
         if d["vendor_id"] == PIONEER_VID and d["usage"] == 1]
    if not c:
        sys.exit("no deck on USB")
    h = open_deck(PIONEER_VID, c[0]["product_id"], 1)
    try:
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)
        reads = []
        for k in range(2):
            t = time.time()
            buf = bytearray()
            for lo, hi in REGIONS:
                for a in range(lo, hi, 128):
                    buf += bytes(fastload.BR32(h, a, 128))[:hi - a]
            reads.append(bytes(buf))
            print(f"read {k + 1}: {len(buf)} bytes in {time.time() - t:.0f} s", flush=True)
            if k == 0:
                time.sleep(3)
    finally:
        h.close()
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, f"viewprobe_{state}.bin")
    open(p, "wb").write(reads[0] + reads[1])
    print(f"saved {p}. RESULT: OK ({state})")


def addr_of(off):
    for lo, hi in REGIONS:
        if off < hi - lo:
            return lo + off
        off -= hi - lo
    return None


def load(state):
    b = open(os.path.join(OUT, f"viewprobe_{state}.bin"), "rb").read()
    n = len(b) // 2
    return b[:n], b[n:]


def diff():
    have = [s for s in STATES if os.path.exists(os.path.join(OUT, f"viewprobe_{s}.bin"))]
    if "base" not in have:
        sys.exit("need the base snapshot first")
    b0, b1 = load("base")
    for s in have:
        if s == "base":
            continue
        x0, x1 = load(s)
        print(f"--- {s} vs base: steady 16-bit words that changed ---")
        hits = 0
        for o in range(0, len(b0) - 1, 2):
            v = [struct.unpack_from("<H", q, o)[0] for q in (b0, b1, x0, x1)]
            if v[0] == v[1] and v[2] == v[3] and v[0] != v[2]:
                s0, s2 = (v[0] ^ 0x8000) - 0x8000, (v[2] ^ 0x8000) - 0x8000
                print(f"  {addr_of(o):#010x}: {v[0]:#06x} -> {v[2]:#06x}   ({s0} -> {s2})")
                hits += 1
                if hits > 120:
                    print("  ...")
                    break


def main():
    a = sys.argv[1:]
    if a[:1] == ["snap"] and len(a) == 2 and a[1] in STATES:
        snap(a[1])
    elif a == ["diff"]:
        diff()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
