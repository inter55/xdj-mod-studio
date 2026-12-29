#!/usr/bin/env python3
"""doubles_test.py [load|same|jump|nobody|autocue|slip|gate|stop|pull|newtrack] -- instant doubles (tools/doubles)
in the emulator with the real audio chip. The linked deck is simulated: its
status record and beat bytes, "playing" a track of the stick from 60 s on, in
audio time. SYNC is held on the screen like a finger would.
autocue / slip / gate: the same with that switched on. stop / pull / newtrack:
somebody presses PLAY/PAUSE, takes the stick out or gets another track loaded
while it is waiting for its beat = it must let go and leave everything alone.
PASS = this deck loads that track and ends up on the same beat (< 60 ms), pad A
is itself again; and the cases where nothing may happen."""
import os
import sys
sys.path[:0] = [".", "tools"]
os.environ["XDJ_DECK_SOUND"] = "0"
from emu.machine import Machine              # noqa: E402
from emu import panl                         # noqa: E402
CASE = sys.argv[1] if len(sys.argv) > 1 else "load"
POS, TAB, REC, BEAT = 0x0C0E6D20, 0x0BA3C060, 0x0A8D0150 + 2 * 0x11C, 0x0A8BE660 + 2
TID = 100


def syms():
    return {ln.split()[2].lstrip("_"): int(ln.split()[0], 16) for ln in open("build/doubles/db.syms")}


def install(mem):
    s = syms(); b = open("build/doubles/db.bin", "rb").read()
    for a in range(s["db_entry"], s["end"], 4): mem.w32(a, 0)
    for i, v in enumerate(b): mem.w8(s["db_entry"] + i, v)
    for pool, prev, ent in ((0x08C92E20, "db_prev", "db_entry"), (0x08D5278C, "db_prev_touch", "db_touch_entry")):
        mem.w32(s[prev], mem.r32(pool)); mem.w32(pool, s[ent])
    return s


def main():
    m = Machine.load("cache/emu_dsp_playing7.pkl"); m.mem.dev.panel_frame = panl.build_frame()
    m.cpu.run(limit=20_000_000); c0, p0 = m.mem.dev.cyc, m.mem.r32(POS)
    m.cpu.run(limit=250_000_000); rate = (m.mem.r32(POS) - p0) / (m.mem.dev.cyc - c0)      # audio ms per cycle
    m = Machine.load("cache/doubles_list.pkl"); mem = m.mem; s = install(mem); bad = []
    st = {"t": 0.0, "cyc": mem.dev.cyc, "play": CASE != "nobody", "sys": mem.r32(0x0B704A80)}
    BEATMS, FIRST = 60000 / 128.0, None

    def chk(ok, t):
        print("  ok  " if ok else "FAIL  ", t, flush=True)
        if not ok: bad.append(t)

    def master():
        """what the other deck's packets would have written by now"""
        now = mem.dev.cyc
        if st["play"]: st["t"] += (now - st["cyc"]) * rate
        st["cyc"] = now
        pos = 60000 + st["t"]
        first = mem.r32(TAB) if mem.r32(0x09D246D0) == TID and mem.r32(0x0BA3C050) else st.get("first", 200)
        st["first"] = first
        n = int((pos - first) / BEATMS) + 1; bar = (n - 1) % 4 + 1
        if st["first"] and mem.r32(0x0BA3C05C) > n and mem.r32(0x09D246D0) == TID: bar = mem.r32(TAB + 8 * (n - 1) + 4)
        for o, v in ((0x20, 4), (0x21, 2), (0x28, 1), (0x29, 3), (0x2A, 1), (0x89, 0x60 if st["play"] else 0x20), (0xA6, bar)): mem.w8(REC + o, v)
        mem.w32(REC + 0x2C, TID); mem.w32(REC + 0xA0, n); mem.w16(REC + 0x92, 0); mem.w8(BEAT, bar)
        return pos

    def run(n, **k):
        for _ in range(max(1, int(n / 1.5e6))):
            mem.dev.panel_frame = panl.build_frame(**k); m.cpu.run(limit=1_500_000); master()
    def where():                                 # the middle of 15 readings (the deck counts in uneven steps)
        v = []
        for _ in range(15): run(3e6); mp = master(); v.append((mem.r32(POS) - mp, mp, mem.r32(POS)))
        q = sorted(v)[7]; return q[1], q[2], q[0]
    st["cyc"] = mem.dev.cyc
    g = lambda n: mem.r32(s[n])
    q0 = 0; q1 = None
    a0 = [mem.r32(0x0B6C4120 + 4 * i) for i in range(4)]
    run(500e6)                                   # the beat clock locks
    sysr = lambda: mem.r32(0x0B704A80)
    if CASE == "autocue":
        t = sysr()
        while sysr() - t < 1500: run(1.5e6, keys=["TimeAcue"])
        run(60e6); m.fb_png("screenshots/doubles_autocue.png") if hasattr(m, "fb_png") else None
    if CASE == "gate":                               # start from the player screen: its message there
        run(12e6, keys=["Browse"]); run(120e6); print("   screen", mem.r32(0x0BA371D4))
    if CASE == "slip": run(9e6, keys=["SlipMode"]); run(60e6); print("   slip word", mem.r32(0x0B6C3E4C))
    if CASE == "gate":
        import mysettings; mem.w8(mysettings.MSGATE, 1)
    t = sysr()
    while sysr() - t < 1300:
        run(1.5e6, touch=(675, 367))
    run(6e6)
    if CASE == "nobody":
        run(100e6); why = g("db_why")
        chk(g("db_runs") == 1 and why == 3 and mem.r32(0x0BA14A1C) != 7 and not mem.r32(0x09D246D0), f"{CASE}: nothing loaded (reason {why})")
    elif CASE in ("stop", "pull", "newtrack"):
        for i in range(600):
            run(5e6)
            if g("db_state") == 6: break
        chk(g("db_state") == 6, "waiting for its beat"); run(60e6)
        if CASE == "stop": run(9e6, keys=["PlayPause"])
        if CASE == "pull": mem.dev.usb.unplug()
        if CASE == "newtrack":                   # its number changes, pad A is the new track's
            mem.w32(0x09D246D0, 77); new = [4 | 1 << 16, 12345, 0xFFFFFFFF, 1851]
            for i in range(4): mem.w32(0x0B6C4120 + 4 * i, new[i])
        for i in range(400):
            run(10e6)
            if g("db_state") == 0: break
        run(200e6); pad = [mem.r32(0x0B6C4120 + 4 * i) for i in range(4)]
        play = mem.r8(0x0A8D0150 + 0x89) & 0x40
        print("   state", g("db_state"), "why", g("db_why"), "playing", play, "pad", [hex(x) for x in pad], "quantize", mem.r32(0x0C0E6B5C), "track", mem.r32(0x09D246D0))
        chk(g("db_state") == 0 and g("db_why") not in (0, 1), "let go")
        if CASE == "newtrack": chk(pad == new, "the new track's pad A was not touched")
        else: chk(pad[0] in (0, 0xFFFFFFFF, a0[0]) or pad[1] != g("cue_ms"), "pad A is not ours any more")
        if CASE == "stop": chk(not play, "stays stopped")
        chk(mem.r32(0x0C0E6B5C) != 0 or CASE == "pull", "QUANTIZE is on again")
    else:
        for i in range(600):
            run(10e6)
            if os.environ.get("DBG") and (i % 4 == 0 or g("db_state") in (4, 5, 7, 8, 9)): print("   ", i, "state", g("db_state"), "len", mem.r32(0x0BA3C050), "pos", mem.r32(POS), "mode", mem.r32(0x0B6C4264), "own", hex(mem.r8(0x0A8D0150 + 0x89)), "pad", mem.r32(0x0B6C3C78), "cue", g("cue_ms"), "lead", g("lead"), "master", int(master()), "sys", mem.r32(0x0B704A80), "lat", g("lat_n"), g("db_lat"), "slot", mem.r32(0x0B6C4124))
            if os.environ.get("QUIET") and (g("db_state") in (7, 8, 9) or st.get("q")):
                st["q"] = 1; print("    q", i, "state", g("db_state"), "pos", mem.r32(POS), "dsp", hex(mem.dev.dspemu.bus.read(0x11837CCC, 4)), "pad", [mem.r32(0x0B6C3C78 + 4 * j) for j in range(3)], "slot", mem.r32(0x0B6C4124), "keys", [hex(mem.r8(0x0B6C7A28 + 84 + j)) for j in range(12)], "snap", [hex(mem.r8(0x0B6C40D8 + j)) for j in range(12)], "miss", g("db_miss"), "why", g("db_why"), "master", int(st["t"]) + 60000, "bf8", mem.dev.dspemu.bus.read(0x11837BF8, 4), "cache", [mem.r32(0x09D247A0 + 4 * j) for j in range(12)])
            if g("db_state") in (5, 8): q0 = max(q0, mem.r32(0x0C0E6B5C))       # (0 while no track is loaded)
            if g("db_state") == 7: q1 = mem.r32(0x0C0E6B5C)
            if CASE == "jump" and g("db_state") == 6 and not st.get("j"): st["j"] = 1; st["t"] += 32 * BEATMS     # the DJ jumps on the other deck
            if g("db_state") == 6 and not st.get("pic"):
                st["pic"] = 1; from ghosttap_emu import fb_png; fb_png(m, f"screenshots/doubles_{CASE}.png")
            if os.environ.get("LEAD") and g("db_state") == 3: mem.w32(s["lead"], int(os.environ["LEAD"]))
            if g("db_state") == 7 and not st.get("dac"): st["dac"] = 1; mem.dev.dspemu.asp1.out.clear(); st["a"] = (mem.r32(POS), hex(mem.dev.dspemu.bus.read(0x11837CCC, 4)))
            if g("db_state") == 0: break
        if os.environ.get("DAC"):
            import numpy as np; run(120e6); np.save(os.environ["DAC"], np.array([int(x) & 0xFFFFFFFF for x in mem.dev.dspemu.asp1.out], np.uint32)); print("   at the press", st.get("a"), "now", mem.r32(POS))
        print("   state", g("db_state"), "why", g("db_why"), "track", mem.r32(0x09D246D0), "start beat", g("db_nb"), "press late by", g("db_err"), "landed wrong", g("db_miss"), "key to sound", g("db_lat"), "sync", mem.r32(0x0B6C4010))
        chk(g("db_why") == 1 and mem.r32(0x09D246D0) == TID, "loaded the other deck's track and ran in")
        if os.environ.get("TRACE"):
            for i in range(40): run(1.5e6); print("    t", i, "pos", mem.r32(POS), "master", int(master()), "pad", mem.r32(0x0B6C3C78), "slot", hex(mem.r32(0x0B6C4120)), mem.r32(0x0B6C4124))
        run(60e6); mp, op, d = where()
        chk(abs(d) < 60, f"same place: this deck {op / 1000:.3f} s, other deck {mp / 1000:.3f} s ({d:+.0f} ms)")
        chk([mem.r32(0x0B6C4120 + 4 * i) for i in range(4)][0] in (a0[0], 0xFFFFFFFF, 0) or mem.r32(0x0B6C412C) != g("db_nb"), "pad A has its own cue back")
        run(150e6); chk(q0 and q1 == 0 and mem.r32(0x0C0E6B5C) != 0, f"QUANTIZE is on again ({q0} -> {q1} -> {mem.r32(0x0C0E6B5C)})"); mp, op, _ = where()
        chk(abs((op - mp) - d) < 25, f"stays there ({op - mp:+.0f} ms)")
        def hold():
            t = sysr()
            while sysr() - t < 1300: run(1.5e6, touch=(675, 367))
            run(20e6)
        if CASE == "load":
            hold(); chk(g("db_why") == 2 and g("db_state") == 0, "held again while this deck plays: refused")
        if CASE == "same":
            run(8e6, keys=["PlayPause"]); run(120e6); chk(not mem.r8(0x0A8D0150 + 0x89) & 0x40, "paused")
            n0 = g("db_done"); hold()
            for i in range(400):
                run(10e6)
                if os.environ.get("DBG") and i % 6 == 0: print("   ", i, "state", g("db_state"), "nb", g("db_nb"), "pad", mem.r32(0x0B6C3C78), mem.r32(0x0B6C3C68), "slot", hex(mem.r32(0x0B6C4120)), mem.r32(0x0B6C4124), "pos", mem.r32(POS), "master", int(master()), "dsp", mem.dev.dspemu.bus.read(0x11837BF8, 4), "own", hex(mem.r8(0x0A8D0150 + 0x89)))
                if g("db_state") == 0: break
            run(60e6); d = mem.r32(POS) - master()
            chk(g("db_done") == n0 + 1 and abs(d) < 60, f"same track, from pause: runs along again ({d:+.0f} ms)")
    print("RESULT:", "FAIL" if bad else "PASS"); return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
