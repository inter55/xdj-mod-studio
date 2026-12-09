#!/usr/bin/env python3
"""link_play_probe.py -- READ-ONLY: find a per-player "playing" flag in the
deck's LINK state RAM, for the phase meter's MASTER CLOCK row.

Why (2026-12-06, Reddit): the two link bar bytes the meter follows
(0x0A8D042E / 0x0A8BE662) carry the MASTER player's bar. When this deck
plays alone it is the master, so the orange row shows its own beats (both
rows move); two decks playing in sync look exactly the same in those bytes.
Telling "only I am playing" from "synced to a playing peer" needs a flag
that says whether the OTHER player is playing.

Run on deck 1 (the one on the USB cable), deck 2 linked, one state each:

    link_play_probe.py snap stop     # both decks stopped
    link_play_probe.py snap peer     # only deck 2 playing
    link_play_probe.py snap own      # only deck 1 playing
    link_play_probe.py snap both     # both playing
    link_play_probe.py diff          # offline: candidate bytes

Each snap is one shell session: two reads of the range ~3 s apart (bytes
that change by themselves are counters, not flags). Writes nothing to the
deck. Files: docs/deck_logs/linkprobe_<state>.bin.
"""
import os
import sys
import time

sys.path[:0] = [".", "tools"]
LO, HI = 0x0A8BE000, 0x0A8D1000          # link state: mirrors + per-player
OUT = os.path.join("docs", "deck_logs")
STATES = ("stop", "peer", "own", "both")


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
            for a in range(LO, HI, 128):
                buf += bytes(fastload.BR32(h, a, 128))
            reads.append(bytes(buf))
            print(f"read {k + 1}: {len(buf)} bytes in {time.time() - t:.0f} s",
                  flush=True)
            if k == 0:
                time.sleep(3)
    finally:
        h.close()
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, f"linkprobe_{state}.bin")
    open(p, "wb").write(reads[0] + reads[1])
    print("wrote", p)


def diff():
    d = {}
    for s in STATES:
        p = os.path.join(OUT, f"linkprobe_{s}.bin")
        if os.path.exists(p):
            b = open(p, "rb").read()
            n = len(b) // 2
            d[s] = (b[:n], b[n:])
    if "peer" not in d or ("stop" not in d and "own" not in d):
        sys.exit("need at least: snap peer, and snap stop or snap own")
    n = len(d["peer"][0])
    hits = []
    for i in range(n):
        # a flag holds still inside each state (both reads equal) ...
        if any(r[0][i] != r[1][i] for r in d.values()):
            continue
        v = {s: r[0][i] for s, r in d.items()}
        # ... and peer-playing differs from every state where the peer stops
        quiet = [v[s] for s in ("stop", "own") if s in v]
        if all(v["peer"] != q for q in quiet) and len(set(quiet)) == 1:
            if "both" in v and v["both"] != v["peer"]:
                continue                       # must follow the PEER only
            hits.append((LO + i, v))
    print(f"{len(hits)} candidate bytes (steady per state, follow the peer):")
    for a, v in hits[:60]:
        print(f"  {a:#010x}  " + "  ".join(f"{s}={x:#04x}" for s, x in v.items()))


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "snap" and sys.argv[2] in STATES:
        return snap(sys.argv[2])
    if len(sys.argv) == 2 and sys.argv[1] == "diff":
        return diff()
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
