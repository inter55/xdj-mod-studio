#!/usr/bin/env python3
"""pairs_apply.py FILE -- a table for SMART into the DECK's memory: tracks mixed
together before (tools/pairs.py) or how much each track drives (tools/energy.py).
Data only, nothing is armed: the magic word goes in last. RAM only."""
import os
import struct
import sys
sys.path.insert(0, "tools")
import energy                                                          # noqa: E402
import pairs                                                           # noqa: E402


def main():
    data = open(sys.argv[1], "rb").read()
    magic, n = struct.unpack_from("<4sI", data)
    if magic == b"PAIR" and n <= pairs.MAX and len(data) == 8 + 4 * n:
        HOME, what = pairs.HOME, f"{n // 2} pairs"
    elif magic == b"ENRG" and n <= energy.MAXID and len(data) == 8 + (n // 2 + 4) // 4 * 4:
        HOME, what = energy.HOME, "energy of the tracks"
    else:
        sys.exit("REFUSED: not a table for SMART")
    import hid
    from xdj700_usb_shell import PIONEER_VID, open_deck, drain
    from rgb_overview_apply import read_block, send
    cands = [d for d in hid.enumerate() if d["vendor_id"] == PIONEER_VID and d["usage"] == 0x01]
    if len(cands) != 1:
        sys.exit(f"found {len(cands)} shell interface(s)")
    h = open_deck(PIONEER_VID, cands[0]["product_id"], 0x01)
    try:
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)
        cur = bytes(read_block(h, HOME, len(data)))
        if cur == data:
            print("RESULT: PASS (already there)")
            return 0
        if any(cur) and cur[:4] != magic:
            sys.exit("FAIL: that memory is in use on this deck - nothing written")

        def lw(a, v):
            q = f"{a:x},{v:x}LW".encode() + b"\r\x00"
            h.write(q + b"\x00" * (26 - len(q)))
            drain(h, 0.05)
        import fastload
        if fastload.install_region(h, HOME, b"\0\0\0\0" + data[4:], fastload.SESSION_BUDGET, cur=cur,
                                   allow_live=list(range(HOME, HOME + len(data)))):
            print("RESULT: PARTIAL - run again")
            return 0
        lw(HOME, struct.unpack("<I", data[:4])[0])
        if bytes(read_block(h, HOME, len(data))) != data:
            sys.exit("FAIL: the table did not read back")
        print(f"RESULT: PASS - {what}")
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())
