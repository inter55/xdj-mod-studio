#!/usr/bin/env python3
"""memwatch.py -- READ-ONLY on the audio chip: is the top 768 KB of its memory
(0xC1F40000..0xC2000000) really unused on this deck? (2026-12-22; room for
Echo / Reverb, docs/TOUCHFX_MEMORY_SURVEY.md tail)

  .venv/bin/python tools/memwatch.py start     deck without mods, no track loaded
  ... play, load, loop, jump, search for a few minutes ...
  .venv/bin/python tools/memwatch.py result    as often as you like

`start` puts a small program (build/memwatch/mw.bin @0x09800000) on the
screen hook. It checksums the area over and over and counts changes; it
writes nothing to the chip. Power-cycle = gone."""
import os
import struct
import sys
import time

sys.path.insert(0, "tools")
OUT = "build/memwatch"
HOOK, STOCK = 0x08C92E20, 0x08E7D278
NP = 768
BASE = int(os.environ.get("MW_RANGE", "0xC1F40000"), 0)     # tests only


def syms():
    s = {}
    for line in open(f"{OUT}/mw.syms"):
        a, _, n = line.split()
        s[n.lstrip("_")] = int(a, 16)
    return s


def verdict(passes, cnt, kind, changes):
    """-> (exit code, text). cnt/kind: NP pages + 2 control pages."""
    if passes < 2:
        return 1, "NOT YET - the area has not been read twice; play on and run result again"
    if cnt[NP + 1]:
        return 1, "UNCLEAR - the chip's program seems to change, so the readings can't be trusted"
    if changes or any(cnt[:NP]):
        n = sum(1 for c in cnt[:NP] if c)
        return 0, f"IN USE - {n} of {NP} KB changed; Echo/Reverb can't live there"
    if not cnt[NP]:
        return 1, ("NOT YET - the chip's audio buffer hasn't changed either: "
                   "load and play a track, then run result again")
    return 0, f"UNUSED SO FAR - 0 of {NP} KB changed in {passes} readings, while the audio buffer did change"


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what not in ("start", "result"):
        sys.exit(__doc__)
    s = syms()
    base = s["mw_entry"]
    img = open(f"{OUT}/mw.bin", "rb").read()
    import hid
    import fastload
    from xdj700_usb_shell import PIONEER_VID, open_deck, drain
    from rgb_overview_apply import br, read_block, send

    def rd32(a):
        return struct.unpack("<I", bytes(br(h, a, 4)))[0]

    def lw(a, v):
        q = f"{a:x},{v:x}LW".encode() + b"\r\x00"
        h.write(q + b"\x00" * (26 - len(q)))
        drain(h, 0.4)
        return rd32(a) == v

    c = [d for d in hid.enumerate() if d["vendor_id"] == PIONEER_VID and d["usage"] == 0x01]
    if len(c) != 1:
        sys.exit(f"found {len(c)} shell interface(s) - is the deck on and connected?")
    h = open_deck(PIONEER_VID, c[0]["product_id"], 0x01)
    try:
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)
        live = rd32(HOOK)
        if what == "result":
            if live != base:
                sys.exit("The watch is not running (the deck was switched off, or start "
                         "never finished). Run start first.")
            words = {k: rd32(s[k]) for k in ("mw_pass", "mw_busy", "mw_frames",
                                             "mw_changes", "mw_nev", "mw_state", "mw_base")}
            cnt = bytes(read_block(h, s["mw_cnt"], NP + 2))
            kind = bytes(read_block(h, s["mw_kind"], NP + 2))
            print(f"  readings {words['mw_pass']}, screens {words['mw_frames']}, "
                  f"port busy {words['mw_busy']}, area {words['mw_base']:08x}")
            print(f"  audio buffer changed {cnt[NP]}x (should be 1 or more), "
                  f"chip program changed {cnt[NP + 1]}x (should be 0)")
            print(f"  empty at the start: {sum(kind[:NP])} of {NP} KB")
            hit = [i for i in range(NP) if cnt[i]]
            if hit:
                print("  changed KB:", " ".join(f"{i}({cnt[i]})" for i in hit[:60]))
                n = min(words["mw_nev"], 24)
                ev = bytes(read_block(h, s["mw_ev"], n * 8))
                for i in range(n):
                    a, p = struct.unpack_from("<II", ev, i * 8)
                    print(f"    KB {a & 0xffff} reading {p} player mode {a >> 16}")
            code, text = verdict(words["mw_pass"], cnt, kind, words["mw_changes"])
            print("RESULT:", text)
            return code
        if live == base:
            print("The watch is already running. Play for a while, then run result.")
            return 0
        if live != STOCK:
            sys.exit(f"REFUSED: mods are active on the deck (screen hook {live:08x}). Switch it "
                     "off and on, leave the mods stick out, and run start again. Nothing written.")
        end = s["end"]
        po = s["mw_prev"] - base
        want = bytearray(img)
        want[po:po + 4] = struct.pack("<I", live)
        bo = s["mw_base"] - base
        want[bo:bo + 4] = struct.pack("<I", BASE)
        want += bytes((end - base + 3 & ~3) - len(want))
        left = fastload.install_region(h, base, bytes(want), fastload.SESSION_BUDGET)
        if left:
            print(f"RESULT: PARTIAL ({left} B left) - run start again")
            return 1
        if not lw(s["mw_state"], 0) or not lw(s["mw_flag"], 0x4D575331):
            sys.exit("FAIL: could not set up the watch - nothing armed")
        if not lw(HOOK, base):
            lw(HOOK, live)
            sys.exit("FAIL: could not switch the watch on - put back")
        t = time.time()
        while time.time() - t < float(os.environ.get("MW_WAIT", "60")):
            if rd32(s["mw_pass"]) >= 1:
                print("RESULT: WATCHING - now play for a few minutes, then run result")
                return 0
            time.sleep(0.5)
        print(f"RESULT: STARTED, first reading not finished (page {rd32(s['mw_page'])} of {NP}) - "
              "wait a minute before loading a track")
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())
