#!/usr/bin/env python3
"""stems_drfirst_patch.py [N] -- change the instant stem mute's start lead
(DR_FIRST, blocks ahead of the playhead) on the RUNNING deck, without a
reinstall. 2026-11-24 deck probe: DR_FIRST 8 was overtaken 4 times (glitch +
delay); 24 = 0.32 s margin. Only for the media build installed 2026-11-24
20:54 (build/stems/sm.bin): the lead is the imm8 of `add #N,r12` at
0x09837BC2 (opcode 0x7Cnn). Fail-stop: reads the halfword first, refuses
anything but 0x7Cnn, writes the one immediate byte (BW, atomic), reads back.
RAM only; a power-cycle clears it. N default 24, `8` = undo."""
import sys
sys.path[:0] = [".", "tools"]
import hid                                             # noqa: E402
from xdj700_usb_shell import PIONEER_VID, open_deck, drain   # noqa: E402
from rgb_overview_apply import br, send                # noqa: E402

ADDR = 0x09837BC2
n = int(sys.argv[1]) if len(sys.argv) > 1 else 24
assert 1 <= n <= 127
c = [d for d in hid.enumerate() if d["vendor_id"] == PIONEER_VID and d["usage"] == 1]
if len(c) != 1:
    sys.exit(f"found {len(c)} shell interface(s)")
h = open_deck(PIONEER_VID, c[0]["product_id"], 1)
try:
    drain(h, 1.0)
    send(h, "$CDJ", 1.5)
    b = bytes(br(h, ADDR, 2))
    print(f"before: {b[1]:02x}{b[0]:02x} (add #{b[0]},r12)")
    if b[1] != 0x7C:
        sys.exit("REFUSED: not the expected instruction - a different stems build is installed; nothing written")
    if b[0] == n:
        print("RESULT: already", n); sys.exit(0)
    q = f"{ADDR:x},{n:x}BW".encode() + b"\r\x00"
    h.write(q + b"\x00" * (26 - len(q)))
    drain(h, 0.5)
    a = bytes(br(h, ADDR, 2))
    print(f"after:  {a[1]:02x}{a[0]:02x}")
    print("RESULT: PASS - start lead", n, "blocks" if a == bytes([n, 0x7C]) else "") if a == bytes([n, 0x7C]) \
        else sys.exit("FAIL: read-back mismatch - power-cycle the deck before playing")
finally:
    h.close()
