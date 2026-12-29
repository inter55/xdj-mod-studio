#!/usr/bin/env python3
"""linked_decks_test.py [MACHINE] [settings|looks|stick|wait|night] -- EMULATOR: UTILITY > LINKED DECKS = SAME
SETTINGS (tools/utility/ut.c ls_tick). The other deck is played by us: its
status record (0x0A8D0150 + player * 0x11C) is written the way the deck's own
receiver stores it. MACHINE = a deck with every mod (mock_install.py)."""
import os, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine           # noqa: E402
from emu import panl                      # noqa: E402
import mysettings as MS, rgb_overview as RO, theme_switch as TS, utility as U      # noqa: E402
REC, OWN = 0x0A8D0150, 0x0A8BE5E8
bad = []


def chk(ok, t):
    print("  ok  " if ok else "FAIL  ", t, flush=True)
    if not ok: bad.append(t)


def check(v): v &= 0x3FFFFFF; return (v ^ v >> 6 ^ v >> 12 ^ v >> 18 ^ v >> 24 ^ 0x2A) & 63
def look_id(n):
    h = 7
    for c in n.encode(): h = (h * 31 + c) & 0xFFFFFFFF
    return h % 254 + 1


def until(run, cond, most, step=40e6):
    """run until cond() holds, `most` at the longest -> did it?"""
    n = 0
    while n < most:
        if cond(): return True
        run(step); n += step
    return cond()


def looks_leg(m, s, run, peer, mine, n, here):
    """a stick with every look, "club" damaged: (1) while a track runs the new
    look waits, without slowing the screen down; (2) the damaged one leaves the
    old look on and is not sent back as a change made here"""
    import subprocess, tempfile
    from emu.usbdisk import open_disk
    from emu.usbhost import MassStorage
    mem, dev = m.mem, m.mem.dev
    d = tempfile.mkdtemp(prefix="looks_"); os.makedirs(d + "/PIONEER"); os.makedirs(d + "/XDJMODS")
    subprocess.run([sys.executable, "tools/looks_file.py", "--stick", d, "1500x", "club", "minimal"], check=True, capture_output=True)
    f = d + "/XDJMODS/LOOKS.BIN"; b = bytearray(open(f, "rb").read())
    cnt = int.from_bytes(b[8:12], "little")
    ent = {bytes(b[16 + 32 * i:32 + 32 * i]).split(b"\0")[0].decode(): 16 + 32 * i for i in range(cnt)}
    at, ln = (int.from_bytes(b[ent["club"] + k:ent["club"] + k + 4], "little") for k in (16, 20))
    b[at + ln // 2] ^= 0x5A; open(f, "wb").write(b)
    u = dev._usb(); u.unplug(); run(10e6)
    dev.usb_disk = open_disk(d); u.stick = MassStorage(dev.usb_disk)
    until(run, lambda: mem.r32(0x0A8BE6A8 + 3 * 0xA4 + 8) == 2, 700e6)      # mounted
    sup, on, nm = s["ut_lsup"], mem.r32(0x09A00000 + 20), mem.r32(0x09A00000 + 36)
    name = lambda: bytes(mem.r8(nm + i) for i in range(16)).split(b"\0")[0].decode()

    def playing(ms):                        # the position moves in small steps, like a running track's (a
        t0 = last = mem.r32(0x0B704A80); n, gaps = mem.r32(sup), []      # check may sleep only a few ms)
        while mem.r32(0x0B704A80) - t0 < ms:                             # -> ms between screen passes, longest first
            playing.pos += 1; mem.w32(0x0C0E6D18, playing.pos); m.cpu.run(limit=8_000)
            if mem.r32(sup) != n: now = mem.r32(0x0B704A80); gaps.append(now - last); n, last = mem.r32(sup), now
        return sorted(gaps, reverse=True)
    playing.pos = 1000
    free = playing(4000)
    peer(20, n & ~255 | look_id("club")); playing(1500)
    busy = playing(4000)
    chk(mem.r32(s["ut_ls"] + 12) != 0, f"the new look is wanted (state {[hex(mem.r32(s['ut_ls'] + 4 * i)) for i in range(4)]}, engine {mem.r32(on)})")
    chk(name() == here and mem.r32(on) == 1, "a track runs: the look waits")
    chk(sum(g > 70 for g in busy) <= sum(g > 70 for g in free),
        f"waiting doesn't stop the screen: longest gaps {busy[:6]} ms, {free[:6]} without ({len(busy)}, {len(free)} passes)")
    if sys.argv[-1] == "wait": return
    until(run, lambda: mem.r32(s["ut_lst"] + 8) == 3, 2500e6); run(100e6); w, v = mine()
    chk(mem.r32(s["ut_lst"] + 8) == 3, f"damaged look file noticed (error {mem.r32(s['ut_lst'] + 8)})")
    chk(name() == here and mem.r32(on) & 1 == 1 and w & 0xFFFF == 20, f"keeps {name()}, not sent back as a change (seq {w & 0xFFFF})")
    peer(21, n & ~255 | look_id("minimal")); until(run, lambda: name() == "minimal", 2500e6); run(100e6)
    chk(name() == "minimal", f"a good one is taken over: {name()}")


def night_leg(m, s, run):
    """day look first, its night version later (start_settings night=1h)"""
    import subprocess, tempfile
    import start_settings as SS
    from emu.usbdisk import open_disk
    from emu.usbhost import MassStorage
    mem, dev = m.mem, m.mem.dev
    d = tempfile.mkdtemp(prefix="looks_"); os.makedirs(d + "/PIONEER"); os.makedirs(d + "/XDJMODS")
    subprocess.run([sys.executable, "tools/looks_file.py", "--stick", d, "1500x", "1500x+day", "club"], check=True, capture_output=True)
    u = dev._usb(); u.unplug(); run(10e6)
    dev.usb_disk = open_disk(d); u.stick = MassStorage(dev.usb_disk)
    until(run, lambda: mem.r32(0x0A8BE6A8 + 3 * 0xA4 + 8) == 2, 700e6)
    nm = mem.r32(0x09A00000 + 36)
    name = lambda: bytes(mem.r8(nm + i) for i in range(16)).split(b"\0")[0].decode()
    put = lambda t: [mem.w8(nm + i, c) for i, c in enumerate(t.encode().ljust(16, b"\0"))]
    put("1500x day")
    mem.w32(s["ut_start"], SS.word({"night": "1h", "brake": "4x"})); run(100e6)
    chk(mem.r32(s["ut_night"]) == 3600000 and mem.r8(MS.MSBRAKE) == 2, f"night after {mem.r32(s['ut_night'])} ms, the other choices too")
    run(400e6); chk(name() == "1500x day", "before the hour: the day look stays")
    mem.w32(s["ut_night"], mem.r32(0x0B704A80)); mem.w32(0x0C0E6D18, 77)
    t0, pos = mem.r32(0x0B704A80), 1000
    while mem.r32(0x0B704A80) - t0 < 4000:              # a track runs (the firmware puts its own position back)
        pos += 1; mem.w32(0x0C0E6D18, pos); m.cpu.run(limit=8_000)
    chk(name() == "1500x day", "after it, a track runs: waits")
    until(run, lambda: name() == "1500x", 2500e6); run(100e6)
    chk(name() == "1500x" and mem.r32(mem.r32(0x09A00000 + 20)) == 1, f"track stopped: {name()} is on")
    chk(mem.r32(s["ut_night"]) == 0, "once only")
    put("club"); mem.w32(s["ut_night"], 1); run(300e6); chk(name() == "club", "a look without a day version is left alone")


def main():
    m = Machine.load(sys.argv[1]); mem = m.mem
    run = lambda n: (setattr(mem.dev, "panel_frame", panl.build_frame()), m.cpu.run(limit=int(n) * 4))
    # the snapshot's screen task may be inside the module (a theme being applied): let it out before the swap
    tick0 = mem.r32(U.TICK)
    mem.w32(U.TICK, U.TICK_STOCK); run(40e6)
    until(run, lambda: mem.r32(TS.TS_DATA) != 0x57535458 or not mem.r8(TS.TS_DATA + 34), 400e6); run(20e6)
    stock = bytes(mem.r8(U.STOCK_TAB + i) for i in range(U.STOCK_N * U.REC))      # today's UTILITY module, freshly started
    base, img, s = U.image(stock)
    for a in range(base, s["end"], 4): mem.w32(a, 0)
    for i, b in enumerate(img): mem.w8(base + i, b)
    for q in U.POOLS: mem.w32(q, s["ut_tab"])
    mem.w32(U.COUNT, U.STOCK_N + U.NOURS); mem.w32(U.TICK, s["ut_tick"])
    rs = {q[2].lstrip("_"): int(q[0], 16) for q in map(str.split, open("build/setrec/sr.syms"))} if os.path.exists("build/setrec/sr.syms") else {}
    if rs and rs["sr_touch_entry"] <= tick0 < rs["end"]:      # the set recorder sits in front of UTILITY, as on a deck
        mem.w32(U.TICK, tick0)
        if os.environ.get("REC"): mem.w32(rs["sr_on"], 1)      # (off is how it starts)
        print("set recorder in front of UTILITY, on:", mem.r32(rs["sr_on"]), "chains to ut_tick:", mem.r32(rs["sr_prev_tick"]) == s["ut_tick"] if "sr_prev_tick" in rs else "?")
    rec = lambda p, o: REC + p * 0x11C + o

    def mine():                              # half of every second the recorder's position is in these bytes
        until(run, lambda: mem.r32(rec(2, 0x114)) >> 24 not in (0x53, 0), 400e6, 5e6)
        return mem.r32(rec(2, 0x114)), mem.r32(rec(2, 0x118)) & 0x3FFFFFF

    def peer(seq, v, name=b"XDJ-700", p=1):
        for i, c in enumerate(name + b"\0"): mem.w8(rec(p, 0x0B) + i, c)
        mem.w32(rec(p, 0x118), v | check(v) << 26); mem.w32(rec(p, 0x114), 0x584D0000 | seq)
    until(run, lambda: mem.r32(s["ut_lsup"]) > 70, 600e6); mem.w32(OWN, 2); run(60e6)      # past "just loaded"
    def quiet(t):                            # looked at all through 2.5 s: both halves of the second
        t0, got = mem.r32(0x0B704A80), set()
        while mem.r32(0x0B704A80) - t0 < 2500: run(2e6); got |= {mem.r32(rec(q, o)) for q in (0, 2) for o in (0x114, 0x118)}
        chk(got == {0}, f"{t} {[hex(x) for x in got - {0}][:3] or ''}")
    quiet("alone: nothing goes out")
    if sys.argv[-1] == "night":
        night_leg(m, s, run)
        print("RESULT:", "FAIL " + "; ".join(bad) if bad else "PASS"); return bool(bad)
    for i, c in enumerate(b"XDJ-700\0"): mem.w8(rec(1, 0x0B) + i, c)       # a stock 700 (or no mods yet)
    run(60e6); w, v0 = mine(); q0 = w & 0xFFFF; chk(w >> 16 == 0x584D and q0 <= 2, f"a second 700: ours goes out, number {q0}, settings {v0:#x}")
    # a change here raises the number
    mem.w8(RO.MODE_ADDR, 1); run(60e6); w, v = mine()
    chk(w >> 16 == 0x584D and q0 < (w & 0xFFFF) <= q0 + 2 and v >> 13 & 3 == 1, f"changed here -> seq {w & 0xFFFF}, waveform {v >> 13 & 3}")
    # the other deck changes: waveform 3-band, brake 4X, cue colours, camelot, theme 2
    n = (v & ~(3 << 13 | 7 << 16 | 3 << 20 | 1 << 22 | 31 << 8)) | 2 << 13 | 2 << 16 | 1 << 20 | 1 << 22 | 2 << 8
    themes = mem.r32(TS.TS_DATA) == 0x57535458
    peer(7, n); until(run, lambda: mine()[0] & 0xFFFF == 7 and (not themes or mem.r8(TS.TS_DATA + 32) == 2), 900e6)
    run(40e6); w, v = mine()
    chk(mem.r8(RO.MODE_ADDR) == 2 and mem.r8(MS.MSBRAKE) == 2 and mem.r32(MS.BRAKE_LIT) == 4 * MS.BRAKE_STOCK
        and mem.r8(MS.MSHCCOL) == 1, "taken over: waveform, brake, cue colours")
    chk(not themes or mem.r8(TS.TS_DATA + 32) == 2, f"taken over: theme {mem.r8(TS.TS_DATA + 32)}")
    chk(w & 0xFFFF == 7 and v == n, f"says the same back: seq {w & 0xFFFF}, {v:#x} == {n:#x}")
    leg = sys.argv[2] if len(sys.argv) > 2 else ""
    took = mem.r32(s["ut_ls"] + 8); run(200e6); chk(mem.r32(s["ut_ls"] + 8) == took, f"taken once ({took})")
    peer(6, v0); run(100e6); chk(mem.r8(RO.MODE_ADDR) == 2, "an older number is ignored")
    peer(9, n ^ 1 << 13); mem.w32(rec(1, 0x118), mem.r32(rec(1, 0x118)) ^ 1 << 27); run(60e6)
    chk(mem.r8(RO.MODE_ADDR) == 2, "a damaged message is ignored")
    # look: off and on again, then one that is not there
    VE = 0x09A00000
    if mem.r32(VE) == 0x31304556 and leg != "settings":
        on = mem.r32(VE + 20); nm = mem.r32(VE + 36)
        here = bytes(mem.r8(nm + i) for i in range(16)).split(b"\0")[0].decode()
        if leg == "wait":
            looks_leg(m, s, run, peer, mine, n, here)
            print("RESULT:", "FAIL " + "; ".join(bad) if bad else "PASS"); return bool(bad)
        peer(10, n & ~255); until(run, lambda: mem.r32(on) == 0, 300e6); run(20e6); chk(mem.r32(on) == 0 and mine()[1] & 255 == 0, f"look {here} -> Classic")
        peer(11, n); until(run, lambda: mem.r32(on) == 1, 400e6); chk(mem.r32(on) == 1, f"Classic -> {here}")
        if leg not in ("stick", "wait"):                   # five tries, 5 s apart: the long part
            peer(12, n & ~255 | look_id("my-own-one")); run(60e6)
            until(run, lambda: mine()[1] & 255 == look_id(here), 4000e6); run(40e6); w, v = mine()
            chk(mem.r32(on) == 1 and v & 255 == look_id(here), f"a look we have not got: keeps {here} (seq {w & 0xFFFF})")
        if leg != "looks":
            looks_leg(m, s, run, peer, mine, n, here)
    # other gear on the network
    peer(0, 0, b"CDJ-3000", 3); run(400e6); quiet("other gear linked: says nothing")
    print("RESULT:", "FAIL " + "; ".join(bad) if bad else "PASS")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
