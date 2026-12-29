#!/usr/bin/env python3
"""viewengine_apply.py -- DECK: a new look for the player + PERFORM screens
(RAM only: switching the deck off brings the stock screen back).

    viewengine_apply.py --screen NAME    3000 1500x club retro minimal studio,
                                         or a design file made in the app (.json)
    viewengine_apply.py --check          read only: is there room, is it in?
    viewengine_apply.py --revert         stock screen back, no power-cycle

Already installed? --screen NAME just swaps the look.

What it does, in this order (nothing is hooked before everything is written
and read back):
  1 the album-cover guard (tools/artguard.py) must be in: our memory is the
    cover decoder's scratch area, which the guard makes ours
  2 reads samples of that memory: all zero or ours, else it stops
  3 writes the engine (tools/viewengine/ve.c) and the two packed screens
  4 hooks: text, touch, display, covers, hidden waveform painter
The deck unpacks the screens itself on the next screen refresh and checks
them; a damaged one is not shown.
"""
import json
import os
import struct
import subprocess
import sys
import time
sys.path[:0] = [".", "tools", "tools/viewengine"]
FLUSH = 0x08C92E20                       # display-flush pool (stock 0x08E7D278)
TPOOLS = (0x08C2F8FC, 0x08C31FC4)        # text blender pools (stock 0x08C2F5C2)
TOUCH = 0x08D5278C                       # hit-tester pool (stock 0x08DD0128)
ARTS, ART0 = (0x08B801A0, 0x08B8F1C4, 0x08B8F370), 0x08B96BBE   # browse row -> cover key (three list types)
PAINT, PAINT0 = 0x08DC4A6C, 0x08DC39B6   # centre painter pool
SYSMS = 0x0B704A80                       # the deck's 1 ms clock
# where the deck keeps these numbers: address | bytes << 28
NUMS = {"ve_a_range": 0x0B6C4014 | 2 << 28, "ve_a_player": 0x0A8BE5E8 | 4 << 28,
        "ve_a_trackno": 0x09D246D4 | 4 << 28}
DATA_OFF, ROOM = 0xD000, 0x1F000         # the player screen, after the engine
DATA7, ROOM7 = 0x09AE0000, 0x60000       # the PERFORM screen
DATA8, ROOM8 = 0x09B40000, 0x20000       # the menu pages (BROWSE, TAG LIST, INFO, MENU, UTILITY)
PACKED = 0x09A40000                      # packed screens wait here (= the waveform buffer, unused
PACKED_MAX = 0xA0000                     # until a screen shows)
LF_BASE = 0x09A2C000                     # tools/lookfont, letters at +0x1000
CODE2 = 0x099F8000                       # ve2.bin, up to the engine (tools/viewengine/build.sh)
AREA = (0x09A00000, 0x09BD8200)          # everything the engine ever touches
NAMES = ("3000", "1500x", "club", "retro", "minimal", "studio", "big-wave")
OUT = "build/viewengine"


def syms():
    return {l.split()[2].lstrip("_"): int(l.split()[0], 16) for l in open(f"{OUT}/ve.syms")}


def checksum(b):
    s = 5381
    for x in b:
        s = (s * 33 + x) & 0xFFFFFFFF
    return s


def look_name(view):
    """16 bytes: the look's name as UTILITY > SCREEN LOOK knows it"""
    n = os.path.basename(view)[:-5] if view.endswith(".json") else view.partition("@")[0].replace("+day", "") + " day" * view.endswith("+day")
    return n.encode("ascii", "replace")[:15].ljust(16, b"\0")


def screens(view):
    """-> (packed bytes for PACKED, the four ve_lz rows) of one look"""
    import lz
    import viewstyles as VS
    if view.endswith(".json"):
        view = json.load(open(view))
    elif view.replace("+day", "").partition("@")[0] not in NAMES:
        sys.exit("--screen: " + ", ".join(NAMES) + " (add +day for the light version) or a design .json")
    base, rows, pack = syms()["ve_head"], [], b""
    import listview
    import lookfont
    for make, dst, room in ((lambda: VS.compile_view(view), base + DATA_OFF, ROOM),
                            (lambda: VS.compile_view(view, True), DATA7, ROOM7),
                            (lambda: listview.compile_list(view), DATA8, ROOM8),
                            (lambda: (lookfont.build(view),), lookfont.DATA, lookfont.ROOM)):
        blob = make()[0]
        if len(blob) > room:
            sys.exit(f"FAIL: this design is too detailed for the deck ({len(blob) // 1024} KB of "
                     f"{room // 1024} KB) - nothing written")
        q = lz.pack(blob)
        assert lz.unpack(q) == blob
        rows.append((PACKED + len(pack), len(q), dst, room, len(blob), checksum(blob)))
        pack += q + b"\0" * (-len(q) % 32)
    if len(pack) > PACKED_MAX:
        sys.exit("FAIL: screens too big - nothing written")
    return pack, struct.pack("<24I", *rows[0], *rows[1], *rows[2], *rows[3])


def main():
    a = sys.argv[1:]
    arg = next((x for x in a if x in ("--check", "--survey", "--revert")), "")
    view = a[a.index("--screen") + 1].replace("cdj-", "") if "--screen" in a else "1500x"
    if os.path.isdir("work/sh-tools/bin"):               # dev tree; the apps ship it built
        subprocess.run(["sh", "tools/viewengine/build.sh"], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["sh", "tools/lookfont/build.sh"], check=True, stdout=subprocess.DEVNULL)
    s = syms()
    base, code = s["ve_head"], open(f"{OUT}/ve.bin", "rb").read()
    assert s["end"] <= base + DATA_OFF and base == AREA[0]
    if not arg:
        pack, rows = screens(view)                       # before touching the deck
        if "--build-only" in a:                          # release test: no deck involved
            print(f"RESULT: PASS - built, {len(pack)} bytes")
            return 0
    import hid
    import fastload
    from xdj700_usb_shell import PIONEER_VID, open_deck, drain
    from rgb_overview_apply import br, read_block, send

    def rd32(h, ad):
        return struct.unpack("<I", bytes(br(h, ad, 4)))[0]

    def lw(h, ad, val):
        q = f"{ad:x},{val:x}LW".encode() + b"\r\x00"
        h.write(q + b"\x00" * (26 - len(q)))
        drain(h, 0.5)

    def connect():
        cands = [d for d in hid.enumerate() if d["vendor_id"] == PIONEER_VID and d["usage"] == 0x01]
        if len(cands) != 1:
            sys.exit(f"FAIL: found {len(cands)} decks on USB - connect ONE deck")
        h = open_deck(PIONEER_VID, cands[0]["product_id"], 0x01)
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)
        return h

    def settings(h):
        """where the deck keeps its numbers; the clock of the CDJ-1500X look"""
        for k, v in NUMS.items():
            lw(h, s[k], v)
        name = look_name(view)                           # UTILITY > SCREEN LOOK shows it
        for i in range(4):
            lw(h, s["ve_name"] + 4 * i, struct.unpack_from("<I", name, 4 * i)[0])
        if os.environ.get("XDJ_NO_CLOCK"):               # recorded for a stick: time unknown then
            return
        lw(h, s["ve_clk_s"], 0xFFFFFFFF)
        lw(h, s["ve_clk_sys"], rd32(h, SYSMS))
        t = time.localtime()
        lw(h, s["ve_clk_s"], t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec)

    def mine(h):
        """our very engine is the first display hook"""
        return rd32(h, FLUSH) == s["ve_entry"] and \
            bytes(read_block(h, base + 0x40, 0x2C0)) == code[0x40:0x300]   # with the addresses in the entry code

    def write(h, ad, want, live, what):
        """piece by piece: each one is read, written and read back once (it used
        to re-read everything before every piece: 14 min for one look)"""
        step = fastload.SESSION_BUDGET & ~127
        for o in range(0, len(want), step):
            part = bytes(want[o:o + step])
            for _ in range(8):
                cur = read_block(h, ad + o, len(part))
                if bytes(cur) == part:
                    break
                left = fastload.install_region(h, ad + o, part, fastload.SESSION_BUDGET,
                                               allow_live=live, cur=cur)
                h.close()
                h = connect()                            # paces itself (30 s)
                if not left:                             # every burst was read back
                    break
            else:
                sys.exit(f"FAIL: could not finish writing ({what}) - nothing hooked")
            print(f"{what}: {min(100, (o + len(part)) * 100 // len(want))} %", flush=True)
        return h

    def send_screens(h):
        """packed screens + their table; the deck unpacks on the next refresh"""
        h = write(h, PACKED, pack, range(PACKED, PACKED + PACKED_MAX), "screens")
        z = struct.unpack("<24I", rows)
        for k in [k for k in range(24) if k % 6] + [18, 12, 6, 0]:  # the four "go" words last
            lw(h, s["ve_lz"] + 4 * k, z[k])
        return h

    def wait_shown(h, done0, bad0):
        for _ in range(20):
            done, bad = rd32(h, s["ve_lz_done"]), rd32(h, s["ve_lz_bad"])
            if bad != bad0:
                sys.exit("FAIL: the deck found the screen data damaged and did not use it - "
                         "switch the deck off and on, then try again")
            if done >= done0 + 4:
                return
            time.sleep(0.5)
        print("note: the deck has not confirmed the new screen yet")

    h = connect()
    try:
        if arg in ("--check", "--survey"):
            if rd32(h, base) == 0x31304556:
                print("RESULT: the new screens are " + ("on" if mine(h) else "in memory but another build"))
                return 0
            for ad in range(CODE2, AREA[1], 0x2000):
                if any(read_block(h, ad, 128)):
                    sys.exit(f"SURVEY FAIL: data at {ad:#x} - nothing written")
            print("SURVEY OK: room for the new screens")
            return 0

        if arg == "--revert":
            if rd32(h, FLUSH) != s["ve_entry"]:
                print("the new screens are not on (or other mods came after them: switch the deck off and on)")
                return 0
            lw(h, s["ve_on"], 0)                         # lets go of the touch spots
            time.sleep(1.5)
            prev, tprev, ttprev = (rd32(h, s[k]) for k in ("ve_prev", "ve_tprev", "ve_ttprev"))
            if rd32(h, PAINT) == s["ve_paint"]:
                lw(h, PAINT, PAINT0)
            for p in ARTS:
                if rd32(h, p) == s["ve_artid"]:
                    lw(h, p, ART0)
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

        fl, th, tp = rd32(h, FLUSH), rd32(h, TOUCH), [rd32(h, p) for p in TPOOLS]
        if fl == s["ve_entry"]:                          # only another look
            if not mine(h):
                sys.exit("FAIL: another version of the screens is on - switch the deck off and on first")
            lw(h, s["ve_on"], 0)
            time.sleep(1.0)
            d0, b0 = rd32(h, s["ve_lz_done"]), rd32(h, s["ve_lz_bad"])
            h = send_screens(h)
            wait_shown(h, d0, b0)
            lw(h, s["ve_on"], 1)
            settings(h)
            print("RESULT: PASS - new look on")
            return 0

        # ---- first install
        for v in [fl, th] + tp:
            if AREA[0] <= v < AREA[1]:
                sys.exit("FAIL: an older version of the screens is hooked in - switch the deck off and on")
            if not 0x08000000 <= v < 0x10000000:
                sys.exit(f"FAIL: hook value {v:#x} looks wrong - nothing written")
        if rd32(h, PAINT) != PAINT0 or any(rd32(h, p) != ART0 for p in ARTS) or tp[0] != tp[1]:
            sys.exit("FAIL: a hook is not stock - nothing written; switch the deck off and on")
        import artguard
        if any(struct.unpack("<H", bytes(read_block(h, x[0], 2)))[0] != x[2] for x in artguard.SITES):
            sys.exit("REFUSED: run tools/artguard.py first (album covers would be unpacked "
                     "over the screen's memory)")
        ours = rd32(h, base) == 0x31304556               # put back with --revert earlier
        if not ours:
            for ad in range(AREA[0], AREA[1], 0x2000):
                if PACKED <= ad < PACKED + len(pack):    # (an install that was cut short)
                    continue
                if any(x and not (ad < base + len(code) and x == code[ad - base + i])
                       for i, x in enumerate(read_block(h, ad, 128)) if ad < base + len(code) or x):
                    sys.exit(f"FAIL: data at {ad:#x} - nothing written; switch the deck off and on")
        want = bytearray(code + b"\0" * (base + DATA_OFF - 0x40 - base - len(code)))
        for sym, val in (("ve_prev", fl), ("ve_tprev", tp[0]), ("ve_ttprev", th), ("ve_on", 1)):
            struct.pack_into("<I", want, s[sym] - base, val)
        live = list(range(base, base + DATA_OFF)) if ours else []
        code2 = open(f"{OUT}/ve2.bin", "rb").read()      # its second piece first: the engine calls into it
        code2 += b"\0" * (-len(code2) % 32)
        h = write(h, CODE2, code2, range(CODE2, AREA[0]) if ours else (), "engine, part 2")
        h = write(h, base, want, live, "engine")
        # the module that draws the look's letters in the deck's lists: code first,
        # its "here I am" word last (the engine calls it when that word is there)
        lf = open("build/lookfont/lf.bin", "rb").read()
        lf += b"\0" * (-len(lf) % 32)
        h = write(h, LF_BASE + 32, lf[32:], range(LF_BASE, LF_BASE + 0x1000) if ours else (), "letters")
        for k in list(range(1, 8)) + [0]:
            lw(h, LF_BASE + 4 * k, struct.unpack_from("<I", lf, 4 * k)[0])
        if bytes(read_block(h, LF_BASE, 32)) != lf[:32]:
            sys.exit("FAIL: write error (letters) - nothing hooked; switch the deck off and on")
        h = send_screens(h)
        scratch = base + DATA_OFF - 0x20
        for val in (0x12345678, 0):
            lw(h, scratch, val)
            if rd32(h, scratch) != val:
                sys.exit("FAIL: write self-test - nothing hooked (deck unchanged)")
        settings(h)

        def undo():
            for ad, v in ((FLUSH, fl), (TOUCH, th), (TPOOLS[0], tp[0]), (TPOOLS[1], tp[1])):
                if rd32(h, ad) != v:
                    lw(h, ad, v)
        for ad, v in ((TPOOLS[0], s["ve_txt"]), (TPOOLS[1], s["ve_txt"]), (TOUCH, s["ve_touch"]),
                      (FLUSH, s["ve_entry"])):           # display last: it starts the engine
            lw(h, ad, v)
            if rd32(h, ad) != v:
                undo()
                sys.exit(f"FAIL: hook {ad:#x} did not verify - all put back")
        wait_shown(h, 0, 0)
        for p in ARTS:
            lw(h, p, s["ve_artid"])
        if any(rd32(h, p) != s["ve_artid"] for p in ARTS):
            for p in ARTS:
                lw(h, p, ART0)
            print("note: covers could not be switched on (everything else works)")
        lw(h, PAINT, s["ve_paint"])
        if rd32(h, PAINT) != s["ve_paint"]:
            lw(h, PAINT, PAINT0)
            print("note: the hidden stock waveform could not be switched off (slower, still works)")
        print(f"RESULT: PASS - the {os.path.basename(view)} look is on")
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())
