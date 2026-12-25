#!/usr/bin/env python3
"""start_settings.py -- STARTING SETTINGS: the UTILITY choices a deck begins
with. They live in RAM and are gone at every power-off; a stick mods file or a
cable install can now bring them along.

    start_settings.py "theme=crimson-red,brake=4x,gate=gate" [--mode rgb]

One 32-bit write, the last of an install (deck_session step 5z): the word
ut_start in the UTILITY module (tools/utility/ut.c st_apply), in the LINKED
DECKS format. The deck applies it once, as if picked by hand, and clears it.
"""
import os
import struct
import sys
import time

sys.path[:0] = [".", "tools"]

MODES = {"blue": 0, "rgb": 1, "3band": 2}
# option -> (choices in UTILITY order, default)
OPTIONS = {
    "brake": (("1x", "2x", "4x", "8x", "15x", "0.5x"), "1x"),
    "gate": (("off", "gate"), "off"),
    "cues": (("8", "a-c", "stock"), "8"),
    "keys": (("notes", "camelot"), "notes"),
    "meter": (("type1", "type2"), "type1"),
    "link": (("same", "own"), "same"),
    # day look first, its night version so many hours after switching on (the
    # deck has no wall clock); needs LOOKS.BIN on the stick
    "night": (("off", "1h", "2h", "3h", "4h", "5h", "6h", "8h", "10h", "12h"), "off"),
}


def theme_list():
    """every saved theme (which of them go on the deck: theme_index)"""
    import theme_switch as TS
    return TS.all_names()


def theme_index(name):
    """its number in UTILITY > THEME; a starting theme is never left out"""
    import theme_switch as TS
    return TS.default_names(first=name).index(name) + 1


def clean(d):
    """only known options with known choices; defaults left out"""
    out = {}
    for k, v in (d or {}).items():
        v = str(v).lower()
        if k in OPTIONS:
            if v not in OPTIONS[k][0]:
                raise ValueError(f"starting settings: {k} can't be {v!r}")
            if v != OPTIONS[k][1]:
                out[k] = v
        elif k == "theme":
            if v and v != "off":
                if v not in theme_list():
                    raise ValueError(f"starting settings: no theme called {v!r}")
                out[k] = v
        else:
            raise ValueError(f"starting settings: unknown option {k!r}")
    return out


def parse(text):
    return clean(dict(p.split("=", 1) for p in text.split(",") if "=" in p))


def text(d):
    return ",".join(f"{k}={v}" for k, v in sorted(clean(d).items()))


def check(v):
    v &= 0x03FFFFFF
    return (v ^ v >> 6 ^ v >> 12 ^ v >> 18 ^ v >> 24 ^ 0x2A) & 63


def word(d, mode="rgb"):
    """the LINKED DECKS settings word (ut.c ls_now); bit 0 = OWN SETTINGS"""
    d = clean(d)
    g = lambda k: OPTIONS[k][0].index(d.get(k, OPTIONS[k][1]))   # noqa: E731
    v = g("link") | MODES[mode] << 13 | (g("meter") == 0) << 15 | g("brake") << 16
    v |= g("gate") << 19 | g("cues") << 20 | g("keys") << 22
    v |= int(d.get("night", "0h")[:-1]) << 1
    if "theme" in d:
        v |= theme_index(d["theme"]) << 8
    return v | check(v) << 26


def syms():
    import utility as U
    return {n.lstrip("_"): int(a, 16) for a, _, n in
            (ln.split() for ln in open(os.path.join(U._out(), "ut.syms")))}


def check_deck(mem, d):
    """emulator tests: does this machine have the settings d?"""
    import mysettings as MS
    import theme_switch as TS
    pm = {ln.split()[2].lstrip("_"): int(ln.split()[0], 16) for ln in open("build/phasemeter/pm.syms")}
    g = lambda k: OPTIONS[k][0].index(d.get(k, OPTIONS[k][1]))   # noqa: E731
    cam = mem.r32(0x09A00000 + 40)                   # view engine: keys as Camelot numbers
    want = {
        "theme": (mem.r8(TS.TS_DATA + 32), theme_index(d["theme"]) if "theme" in d else 0),
        "brake": (mem.r8(MS.MSBRAKE), g("brake")),
        "brake length": (mem.r32(MS.BRAKE_LIT), int(MS.BRAKE_STOCK * MS.BRAKES[g("brake")][1])),
        "gate": (mem.r8(MS.MSGATE), g("gate")), "cues": (mem.r8(MS.MSHCCOL), g("cues")),
        "night": (mem.r32(syms()["ut_night"]), int(d.get("night", "0h")[:-1]) * 3600000),
        "keys": (mem.r32(cam) if cam else g("keys"), g("keys")),
        "taken once": (mem.r32(syms()["ut_stn"]), 1), "used up": (mem.r32(syms()["ut_start"]), 0)}
    if mem.r32(pm["pm_prev"]):                        # (a flash file can come without the meter)
        want["meter"] = (mem.r32(pm["pm_mode"]), 1 - g("meter"))
    bad = {k: v for k, v in want.items() if v[0] != v[1]}
    print("starting settings on the deck:", "all right" if not bad else f"WRONG {bad}", flush=True)
    return not bad


def from_deck(r32, r8):
    """what UTILITY is set to on a deck right now -> the same options, {} when
    our rows are not running there (read only; LINKED DECKS / night are not kept
    at a fixed place, so they are left alone)"""
    import mysettings as MS
    import theme_switch as TS
    import utility as U
    s = syms()
    if r32(U.TICK) != s["ut_tick"]:
        return {}
    pick = lambda k, i: OPTIONS[k][0][i] if i < len(OPTIONS[k][0]) else OPTIONS[k][1]   # noqa: E731
    d = {"brake": pick("brake", r8(MS.MSBRAKE)), "gate": pick("gate", int(r8(MS.MSGATE) != 0)),
         "cues": pick("cues", r8(MS.MSHCCOL))}
    pm = {ln.split()[2].lstrip("_"): int(ln.split()[0], 16) for ln in open("build/phasemeter/pm.syms")}
    if r32(pm["pm_prev"]):
        d["meter"] = pick("meter", int(r32(pm["pm_mode"]) != 1))
    if r32(0x09A00000) == 0x31304556 and r32(0x09A00000 + 40):
        d["keys"] = pick("keys", int(r32(r32(0x09A00000 + 40)) == 1))
    d["theme"] = "off"
    if r32(TS.TS_BASE) and r32(TS.TS_DATA) == 0x57535458:
        cur = r8(TS.TS_DATA + 32)
        if 0 < cur <= r32(TS.TS_DATA + 12):
            at = TS.TS_DATA + r32(TS.TS_DATA + 28) + 16 * (cur - 1)
            nm = bytes(r8(at + i) for i in range(16)).split(b"\0")[0].decode("ascii", "replace").lower()
            d["theme"] = next((t for t in theme_list() if t[:16] == nm or t[:15] == nm), "off")
    return d


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if not a:
        print(__doc__)
        return 2
    mode = sys.argv[sys.argv.index("--mode") + 1] if "--mode" in sys.argv else "rgb"
    d = parse(a[0])
    val, s = word(d, mode), syms()
    import hid
    import utility as U
    from rgb_overview_apply import br, send
    from xdj700_usb_shell import PIONEER_VID, drain, open_deck
    c = [x for x in hid.enumerate() if x["vendor_id"] == PIONEER_VID and x["usage"] == 0x01]
    if len(c) != 1:
        sys.exit(f"found {len(c)} shell interface(s)")
    h = open_deck(PIONEER_VID, c[0]["product_id"], 0x01)

    def rd32(x):
        return struct.unpack("<I", bytes(br(h, x, 4)))[0]
    try:
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)
        if rd32(U.TICK) != s["ut_tick"]:
            sys.exit("FAIL: the UTILITY rows are not running on this deck - nothing written")
        q = f"{s['ut_start']:x},{val:x}LW".encode() + b"\r\x00"
        h.write(q + b"\x00" * (26 - len(q)))
        drain(h, 0.5)
        t0 = time.time()
        while time.time() - t0 < 20:
            now = rd32(s["ut_start"])        # the deck clears it when it takes it
            if now == 0:
                print(f"RESULT: PASS - taken over by the deck ({text(d)})")
                return 0
            if now not in (0, val):
                sys.exit(f"FAIL: read back {now:#x}, wrote {val:#x}")
            time.sleep(0.02)
        sys.exit("FAIL: written, but the deck did not take it (its screen task is busy?)")
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())
