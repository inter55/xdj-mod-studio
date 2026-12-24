#!/usr/bin/env python3
"""two_decks_test.py -- TWO emulated XDJ-700s (QEMU, real firmware, "With
mods" image) joined by an emulated LINK cable, no router (both give themselves
a 169.254 address), no root. A setting changed on one must show up on the
other: UTILITY > LINKED DECKS (tools/utility/ut.c ls_tick).
OUT OF DATE: live sharing is gone, a deck only takes a linked deck's saved
settings when it starts (tools/settings_kept_test.py), so the legs that expect
a change to arrive on the other deck fail now."""
import os, re, socket, subprocess, sys, threading, time
sys.path[:0] = [".", "tools"]
os.environ["XDJ_QEMU_AUDIO"] = "none"
OWN_MAC = 0x0B707E20                     # the deck's own address, from its settings store
MODEB, BRAKE, GATE, HCC = None, None, None, None


def child(n):
    """one deck; commands on stdin: r ADDR | w ADDR BYTE | shot NAME | q"""
    os.environ["XDJ_QEMU_NETDEV"] = "socket,id=djlink," + ("listen" if n == 1 else "connect") + "=127.0.0.1:47701"
    os.environ["CDJ_ETHER_MAC"] = f"02:00:00:00:00:0{n}"
    os.environ["CDJ_MPOKE"] = f"0x{OWN_MAC:08X}:0x02:1,0x{OWN_MAC + 5:08X}:0x0{n}:1"
    from emu import qemu_app
    app = qemu_app.QemuApp(headless=True); app.view = "screen"
    if os.environ.get("LOOKSTICK"): app.look = "3000"      # the look leg needs the engine in the image
    on = [1]

    def ticker():
        t = time.time()
        while on:
            now = time.time()
            try: app.tick(now - t)
            except Exception: pass
            t = now; time.sleep(1 / 60)
    threading.Thread(target=ticker, daemon=True).start()
    app._boot("With mods", "qemu-mods", None)
    gp = 47710 + n

    def poke(a, v):
        app.monitor(f"gdbserver tcp:127.0.0.1:{gp}")
        s = socket.create_connection(("127.0.0.1", gp), 5); s.settimeout(5)

        def cmd(p):
            s.sendall(b"+$" + p + b"#%02x" % (sum(p) & 255)); out = b""
            while not re.search(rb"\$[^#]*#..", out): out += s.recv(4096)
            return out
        cmd(b"?"); r = cmd(b"M%x,1:%02x" % (a, v)); s.sendall(b"+$D#44"); time.sleep(.3); s.close()
        app.monitor("gdbserver none"); return b"OK" in r
    print("READY", flush=True)
    for ln in sys.stdin:
        w = ln.split()
        if w[0] == "r": print("=", app.read32(int(w[1], 16)), flush=True)
        elif w[0] == "w": print("=", int(poke(int(w[1], 16), int(w[2], 16))), flush=True)
        elif w[0] == "usb": app.insert_usb(w[1]); print("= 1", flush=True)
        elif w[0] == "shot":
            from PIL import Image
            with app.rfb.lock: Image.fromarray(app.rfb.fb[:480, :800].copy()).save(w[1])
            print("= 1", flush=True)
        else: break
    on.clear(); app.close()


def look_leg(ask, r, byte, us, me, stick):
    """deck 1 gets a stick with XDJMODS/LOOKS.BIN and the look "1500x"; deck 2
    (no stick) must take it over LINK without its screen task stopping"""
    VE_HEAD = 0x09A00000
    mnt = lambda d, pl: r(d, 0x0A8BE6A8 + pl * 0x3FC + 3 * 0xA4 + 8)
    ask(0, f"usb {stick}"); t = time.time()
    while time.time() - t < 120 and mnt(0, 0) != 2: time.sleep(2)
    print(f"  deck 1 stick mounted: {mnt(0, 0)} after {time.time() - t:.0f} s", flush=True)
    t = time.time()
    while time.time() - t < 120 and mnt(1, me[0]) != 2: time.sleep(2)
    print(f"  deck 2 sees deck 1's stick: {mnt(1, me[0])} after {time.time() - t:.0f} s", flush=True)
    von = [r(d, r(d, VE_HEAD + 20)) for d in (0, 1)]
    look = r(0, VE_HEAD + 36)
    print(f"  VE_ON {von}, deck 1 look name at {look:#x}", flush=True)
    for i, c in enumerate(b"1500x\0"):
        ask(0, f"w {look + i:#x} {c:x}")
    ask(0, f"w {r(0, VE_HEAD + 20):#x} 1")
    lsup, lst = us["ut_lsup"], us["ut_lst"]
    t = time.time(); prev = r(1, lsup); worst = 0; last = time.time(); done = False
    while time.time() - t < 240:
        time.sleep(1); a = r(1, lsup); now = time.time()
        if a != prev: worst = max(worst, now - last); last = now; prev = a
        nm = bytes(byte(1, r(1, VE_HEAD + 36) + i) for i in range(4))
        if nm == b"1500" and (r(1, r(1, VE_HEAD + 20)) or 0) & 3 == 1: done = True; break
    worst = max(worst, time.time() - last)
    print(f"  {'ok  ' if done and worst < 3 else 'FAIL'} look over LINK: deck 2 has it {done} after {time.time() - t:.0f} s, "
          f"longest screen-task stop {worst:.1f} s, ut_lst {[r(1, lst + 4 * i) for i in range(4)]}", flush=True)
    return done and worst < 3


def main():
    import mysettings as MS, rgb_overview as RO, utility as U
    us = {l.split()[2].lstrip("_"): int(l.split()[0], 16) for l in open("build/utility/ut.syms")}
    D = []
    for n in (1, 2):
        D.append(subprocess.Popen([sys.executable, __file__, "--deck", str(n)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, bufsize=1))
        time.sleep(3)

    def ask(d, c):
        D[d].stdin.write(c + "\n"); D[d].stdin.flush()
        while True:
            l = D[d].stdout.readline()
            if not l: raise SystemExit(f"deck {d + 1} died")
            if l.startswith("="): return int(l.split()[1]) if l.split()[1] != "None" else None
    r = lambda d, a: ask(d, f"r {a:#x}")
    rec = lambda p, o: 0x0A8D0150 + p * 0x11C + o
    byte = lambda d, a: (r(d, a & ~3) or 0) >> 8 * (a & 3) & 255
    ok = True
    try:
        for d in D:
            while "READY" not in (l := d.stdout.readline()):
                if not l: raise SystemExit("a deck did not start")
        t0 = time.time(); me = [0, 0]
        while time.time() - t0 < 240:
            time.sleep(5); me = [r(d, 0x0A8BE5E8) for d in (0, 1)]
            if all(me) and me[0] != me[1] and r(0, rec(me[1], 0x114)) and r(1, rec(me[0], 0x114)): break
        print(f"players {me}, linked after {time.time() - t0:.0f} s", flush=True)
        for d in (0, 1):                     # what each deck says about itself, and what it sees
            nm = bytes(byte(d, rec(me[1 - d], 0x0B) + i) for i in range(8))
            print(f"  deck {d + 1}: slot0 +114 {r(d, rec(0, 0x114)) or 0:#x} own +114 {r(d, rec(me[d], 0x114)) or 0:#x} +118 {r(d, rec(me[d], 0x118)) or 0:#x}; "
                  f"ut_ls {[hex(r(d, us['ut_ls'] + 4 * i) or 0) for i in range(4)]}; "
                  f"other's name {nm}; other +0x20 {byte(d, rec(me[1 - d], 0x20))}", flush=True)
        a, b = r(0, rec(me[1], 0x114)), r(1, rec(me[0], 0x114))
        print(f"deck 1 hears {a:#x}, deck 2 hears {b:#x}; tick {r(0, U.TICK):#x}")
        ok &= (a >> 16 == 0x584D) and (b >> 16 == 0x584D)
        for who, ad, v, nm in ((0, RO.MODE_ADDR, 2, "waveform"), (1, MS.MSHCCOL, 1, "cue colours"), (0, MS.MSGATE, 1, "gate"), (1, RO.MODE_ADDR, 1, "waveform back")):
            was = byte(1 - who, ad); ask(who, f"w {ad:#x} {v:x}"); t = time.time()
            while time.time() - t < 25 and byte(1 - who, ad) != v: time.sleep(.3)
            g = byte(1 - who, ad); ok &= g == v and byte(who, ad) == v
            print(f"  {'ok  ' if g == v else 'FAIL'} {nm} set to {v} on deck {who + 1}: deck {2 - who} had {was}, now {g} after {time.time() - t:.1f} s", flush=True)
        # 2.1.1: the heavy ones (theme recolour, MODS OFF) -- and deck 2 must keep running
        import theme_switch as TS
        alive = lambda d: r(d, us["ut_lsup"]) or 0
        print(f"  themes: deck 1 magic {r(0, TS.TS_DATA) or 0:#x} nt {r(0, TS.TS_DATA + 12)}; deck 2 magic {r(1, TS.TS_DATA) or 0:#x}", flush=True)
        for who, ad, v, nm in ((0, TS.TS_DATA + 32, 2, "theme"), (1, TS.TS_DATA + 32, 0, "theme back"),
                               (0, MS.MSOFF, 1, "mods off"), (0, MS.MSOFF, 0, "mods on")):
            other = 1 - who
            if nm.startswith("theme") and not r(other, TS.TS_DATA): print(f"  skip {nm}: no themes baked"); continue
            a0 = alive(other); ask(who, f"w {ad:#x} {v:x}"); t = time.time()
            while time.time() - t < 30 and byte(other, ad) != v: time.sleep(.5)
            g = byte(other, ad); time.sleep(4); a1 = alive(other); time.sleep(4); a2 = alive(other)
            run = a2 > a1 > a0
            ok &= g == v and run
            print(f"  {'ok  ' if g == v and run else 'FAIL'} {nm} = {v} on deck {who + 1}: deck {other + 1} now {g} "
                  f"after {time.time() - t:.1f} s, its screen task ticks {a0} -> {a1} -> {a2}", flush=True)
        stick = os.environ.get("LOOKSTICK")     # 2.1.1: a look picked on deck 1 comes over LINK
        if stick:
            ok &= look_leg(ask, r, byte, us, me, stick)
        for d in (0, 1): ask(d, f"shot screenshots/two_decks_{d + 1}.png")
    finally:
        for d in D:
            try: d.stdin.write("q\n"); d.stdin.flush(); d.wait(8)
            except Exception: d.kill()
    print("RESULT:", "PASS" if ok else "FAIL"); return not ok


if __name__ == "__main__":
    sys.exit(child(int(sys.argv[2])) if "--deck" in sys.argv else main())
