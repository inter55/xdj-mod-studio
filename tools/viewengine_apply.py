#!/usr/bin/env python3
"""viewengine_apply.py -- the CDJ-3000 / CDJ-1500X screen style on the DECK's
main screen (tools/viewengine/ve.c + a screen compiled by cdjview.py;
emulator PASS: tools/viewengine_test.py cdj-3000 / cdj-1500x).
RAM only: switching the deck off = the stock screen again.

  --survey           READ-ONLY. The engine's memory must read zero. Run it
                     TWICE: once with no track loaded, once with a track
                     PLAYING (memory empty at idle is not always free:
                     2026-10-12). Both are remembered for this deck.
  --screen 3000|1500x  (install) write the engine + the screen, then hook it
                     in (text hooks first, the display hook last)
  --revert           the engine lets go of the touch spots, then the hooks
                     go back to what they chained

Each install session writes at most 32 KB, then the next one starts after
the usual 30 s pause (about 3 sessions). Leave the deck on the main screen.
"""
import os
import struct
import sys
import time

sys.path.insert(0, "tools")
sys.path.insert(0, "tools/viewengine")
FLUSH = 0x08C92E20                       # display-flush pool (stock 0x08E7D278)
TPOOLS = (0x08C2F8FC, 0x08C31FC4)        # text blender pools (stock 0x08C2F5C2)
TOUCH = 0x08D5278C                       # hit-tester pool (stock 0x08DD0128): the menu icon
LEN150 = 0x0BA3C050                      # track length; 0 = no track loaded
SYSMS = 0x0B704A80                       # the deck's 1 ms clock
# where the deck keeps these numbers (view_probe.py; 0 = not found yet: the
# field stays blank). Value = address | bytes << 28
NUMS = {"ve_a_range": 0x0B6C4014 | 2 << 28, "ve_a_player": 0, "ve_a_trackno": 0}
BIG = (0x09A40000, 0x09BC1000)           # waveform ring + track data copies (ve.c VE_RING..VE_S6+MAX)
OUT = "build/viewengine"


def syms():
    return {l.split()[2].lstrip("_"): int(l.split()[0], 16) for l in open(f"{OUT}/ve.syms")}


def main():
    a = sys.argv[1:]
    arg = next((x for x in a if x in ("--survey", "--revert")), "")
    screen = a[a.index("--screen") + 1] if "--screen" in a else "1500x"
    if screen not in ("3000", "1500x"):
        sys.exit("--screen 3000 or 1500x")
    import subprocess
    subprocess.run(["sh", "tools/viewengine/build.sh"], check=True, stdout=subprocess.DEVNULL)
    s = syms()
    base, end = s["ve_head"], s["end"]
    data = base + 0x8000
    assert end <= data, "engine code + work area run into the screen data"
    import hid
    from xdj700_usb_shell import PIONEER_VID, open_deck, drain
    from rgb_overview_apply import br, read_block, send

    def rd32(h, ad):
        return struct.unpack("<I", bytes(br(h, ad, 4)))[0]

    def lw(h, ad, val):
        q = f"{ad:x},{val:x}LW".encode() + b"\r\x00"
        h.write(q + b"\x00" * (26 - len(q)))
        drain(h, 0.5)

    def set_clock(h):
        """the screen's clock: the Mac's time of day + the deck's 1 ms clock now"""
        lw(h, s["ve_clk_s"], 0xFFFFFFFF)
        lw(h, s["ve_clk_sys"], rd32(h, SYSMS))
        t = time.localtime()
        lw(h, s["ve_clk_s"], t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec)
        for k, v in NUMS.items():
            lw(h, s[k], v)
        print(f"clock set to {t.tm_hour:02d}:{t.tm_min:02d}")

    def connect():
        cands = [d for d in hid.enumerate()
                 if d["vendor_id"] == PIONEER_VID and d["usage"] == 0x01]
        if len(cands) != 1:
            sys.exit(f"found {len(cands)} shell interface(s) - connect ONE deck")
        h = open_deck(PIONEER_VID, cands[0]["product_id"], 0x01)
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)
        return h

    blob_max = 0x20000                                  # room kept for a screen
    tag = f"{base:08x}.{data + blob_max:08x}.{BIG[0]:08x}.{BIG[1]:08x}"
    ok_dir = os.path.expanduser("~/.xdj700_viewengine")
    os.makedirs(ok_dir, exist_ok=True)

    h = connect()
    try:
        serial = str(getattr(h, "serial", "") or "deck")
        okf = os.path.join(ok_dir, f"{serial}.{tag}")
        seen = set(open(okf).read().split()) if os.path.exists(okf) else set()
        fl = rd32(h, FLUSH)
        tp = [rd32(h, p) for p in TPOOLS]
        th = rd32(h, TOUCH)
        print(f"display hook {fl:#x}, text hooks {tp[0]:#x} {tp[1]:#x}, touch hook {th:#x} "
              f"(engine {base:#x})")

        if arg == "--survey":
            state = "track" if rd32(h, LEN150) else "idle"
            if fl == s["ve_entry"]:
                sys.exit("the engine is installed: switch the deck off and on first")
            blk = read_block(h, base, data + blob_max - base)
            nz = [i for i, b in enumerate(blk) if b]
            if nz:
                sys.exit(f"SURVEY FAIL ({state}): {len(nz)} non-zero bytes from "
                         f"{base + nz[0]:#x} - nothing written")
            bad = 0
            for ad in range(BIG[0], BIG[1], 0x800):     # 128 B of every 2 KB
                if any(read_block(h, ad, 128)):
                    bad = ad
                    break
            if bad:
                sys.exit(f"SURVEY FAIL ({state}): data at {bad:#x} - nothing written")
            seen.add(state)
            open(okf, "w").write(" ".join(sorted(seen)) + "\n")
            print(f"SURVEY OK ({state}): engine memory reads empty")
            if seen != {"idle", "track"}:
                print("now run --survey again with "
                      + ("a track PLAYING" if state == "idle" else "NO track loaded"))
            return 0

        if arg == "--revert":
            # the engine on the deck may be an older build: take the symbol
            # table whose entries match the deck's own header (+4 entry,
            # +12 ve_prev, +20 ve_on)
            head = [rd32(h, base + 4 * k) for k in range(7)]
            for cand in (f"{OUT}/ve.syms", "build/viewengine_deck0/ve.syms"):
                if not os.path.exists(cand):
                    continue
                cs = {l.split()[2].lstrip("_"): int(l.split()[0], 16) for l in open(cand)}
                if (head[1], head[3], head[5]) == (cs["ve_entry"], cs["ve_prev"], cs["ve_on"]):
                    s = cs
                    print(f"engine on the deck = {cand}")
                    break
            if fl != s["ve_entry"]:
                print("the engine is not first on the display hook - switch the deck off and on")
                return 0
            lw(h, s["ve_on"], 0)                        # engine lets go of the touch spots
            time.sleep(3)
            if rd32(h, s["ve_zones_on"]):
                print("warning: touch spots not handed back yet (main screen not showing?)")
            prev, tprev, ttprev = rd32(h, s["ve_prev"]), rd32(h, s["ve_tprev"]), rd32(h, s["ve_ttprev"])
            lw(h, FLUSH, prev)
            if rd32(h, TOUCH) == s["ve_touch"]:
                lw(h, TOUCH, ttprev)
            for p in TPOOLS:
                if rd32(h, p) == s["ve_txt"]:
                    lw(h, p, tprev)
            if (rd32(h, FLUSH) != prev or rd32(h, TOUCH) == s["ve_touch"]
                    or any(rd32(h, p) == s["ve_txt"] for p in TPOOLS)):
                sys.exit("FAIL: hooks not all restored - switch the deck off and on")
            print("RESULT: reverted (stock screen back)")
            return 0

        # ---- install ------------------------------------------------------
        if seen != {"idle", "track"}:
            sys.exit("REFUSED: run --survey with no track AND with a track playing first "
                     f"(done: {', '.join(sorted(seen)) or 'none'})")
        if fl == s["ve_entry"] and (rd32(h, base + 12), rd32(h, base + 20)) == (s["ve_prev"], s["ve_on"]) \
                and bytes(read_block(h, base + 0x100, 256)) == open(f"{OUT}/ve.bin", "rb").read()[0x100:0x200]:
            print("RESULT: PASS (already installed) - --revert first to change the screen")
            return 0
        for v in [fl, th] + tp:
            if base <= v < data + blob_max:
                sys.exit("FAIL: an older engine is still hooked in - run --revert first (nothing written)")
            if not 0x08000000 <= v < 0x10000000:
                sys.exit(f"FAIL: hook value {v:#x} looks wrong - nothing written")
        if tp[0] != tp[1]:
            sys.exit("FAIL: the two text hooks differ (another mod?) - nothing written")
        import cdjview
        blob, _img = cdjview.compile_view(screen)
        if len(blob) > blob_max:
            sys.exit("FAIL: screen data too big")
        code = open(f"{OUT}/ve.bin", "rb").read()
        want = bytearray(data + len(blob) - base)
        want[:len(code)] = code
        want[data - base:] = blob

        def put(sym, val):
            o = s[sym] - base
            want[o:o + 4] = struct.pack("<I", val)
        put("ve_prev", fl)
        put("ve_tprev", tp[0])
        put("ve_ttprev", th)
        put("ve_on", 1)
        put("ve_blob", data)
        live = list(range(base + len(code), data))      # work area (reruns after --revert)
        for k in ("ve_prev", "ve_tprev", "ve_ttprev", "ve_on", "ve_nprev", "ve_clk_s", "ve_clk_sys",
                  "ve_a_range", "ve_a_player", "ve_a_trackno"):
            live += list(range(s[k], s[k] + 4))
        if bytes(read_block(h, data, 4)) == b"VE01":   # our own earlier screen (engine unhooked)
            live += list(range(data, data + blob_max))
        if rd32(h, base) == 0x31304556:                 # our own earlier engine (unhooked, checked above)
            live += list(range(base, data))
        import fastload
        for _ in range(12):
            cur = read_block(h, base, len(want))
            bad = [i for i, (x, y) in enumerate(zip(cur, want)) if x != y and x and base + i not in live]
            if bad:
                sys.exit(f"FAIL: +{bad[0]:#x} holds foreign data - nothing more written")
            if bytes(cur) == bytes(want):
                break
            left = fastload.install_region(h, base, bytes(want), fastload.SESSION_BUDGET,
                                           allow_live=live, cur=cur)
            print(f"written; {left} B left")
            h.close()
            h = connect()                               # paces itself (30 s)
        else:
            sys.exit("FAIL: could not finish writing - nothing hooked (deck unchanged)")
        if bytes(read_block(h, base, len(want))) != bytes(want):
            sys.exit("FAIL: verify - nothing hooked (deck unchanged)")
        scratch = data - 4
        for val in (0x12345678, 0):
            lw(h, scratch, val)
            if rd32(h, scratch) != val:
                sys.exit("FAIL: LW self-test - nothing hooked (deck unchanged)")
        for p in TPOOLS:                                # text first: harmless on its own
            lw(h, p, s["ve_txt"])
        if any(rd32(h, p) != s["ve_txt"] for p in TPOOLS):
            for p in TPOOLS:
                lw(h, p, tp[0])
            sys.exit("FAIL: text hook verify - restored")
        lw(h, TOUCH, s["ve_touch"])                      # harmless before the display hook
        if rd32(h, TOUCH) != s["ve_touch"]:
            lw(h, TOUCH, th)
            for p in TPOOLS:
                lw(h, p, tp[0])
            sys.exit("FAIL: touch hook verify - restored")
        lw(h, FLUSH, s["ve_entry"])
        if rd32(h, FLUSH) != s["ve_entry"]:
            lw(h, FLUSH, fl)
            lw(h, TOUCH, th)
            for p in TPOOLS:
                lw(h, p, tp[0])
            sys.exit("FAIL: display hook verify - restored")
        set_clock(h)
        print(f"RESULT: PASS - the CDJ-{screen.upper()} screen is on. Undo: --revert, "
              "or switch the deck off")
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())
