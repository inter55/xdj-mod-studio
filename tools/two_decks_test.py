#!/usr/bin/env python3
"""two_decks_test.py -- TWO emulated XDJ-700s (QEMU, real firmware, "With
mods" image) joined by an emulated LINK cable, no router (both give themselves
a 169.254 address), no root. A setting changed on one must show up on the
other: UTILITY > LINKED DECKS (tools/utility/ut.c ls_tick)."""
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
        elif w[0] == "shot":
            from PIL import Image
            with app.rfb.lock: Image.fromarray(app.rfb.fb[:480, :800].copy()).save(w[1])
            print("= 1", flush=True)
        else: break
    on.clear(); app.close()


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
        for d in (0, 1): ask(d, f"shot screenshots/two_decks_{d + 1}.png")
    finally:
        for d in D:
            try: d.stdin.write("q\n"); d.stdin.flush(); d.wait(8)
            except Exception: d.kill()
    print("RESULT:", "PASS" if ok else "FAIL"); return not ok


if __name__ == "__main__":
    sys.exit(child(int(sys.argv[2])) if "--deck" in sys.argv else main())
