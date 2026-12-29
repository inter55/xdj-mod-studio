#!/usr/bin/env python3
"""doubles_two_decks_test.py -- instant doubles with TWO emulated XDJ-700s
(QEMU, real firmware "With mods", real audio-chip program) on an emulated LINK
cable. The library stick is in deck 1 only. Deck 1 plays a track; SYNC is held
on deck 2. PASS = deck 2 loads the same track over LINK and runs within 80 ms
of deck 1. ~3 min (two decks in real time)."""
import os, re, socket, subprocess, sys, threading, time
sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_QEMU_AUDIO", "none")
OWN_MAC, STICK = 0x0B707E20, os.path.abspath(os.environ.get("STICK", "cache/trackchange_stick"))
OUT = "build/doubles_qemu"


def child(n):
    os.environ["XDJ_QEMU_NETDEV"] = "socket,id=djlink," + ("listen" if n == 1 else "connect") + "=127.0.0.1:47721"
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
    print("READY", flush=True)
    for ln in sys.stdin:
        w = ln.split(); o = 1
        if w[0] == "r":                                  # several words in one go, with the time they were read
            v = []
            for a in w[1:]:
                try: v.append(app.read32(int(a, 16)))
                except Exception: v.append(None)
            o = f"{time.time():.4f} " + " ".join(str(x) for x in v)
        elif w[0] == "w32":                              # one word, through the debugger's door
            gp = 47730 + n; app.monitor(f"gdbserver tcp:127.0.0.1:{gp}"); g = socket.create_connection(("127.0.0.1", gp), 5); g.settimeout(5)
            for c in ("?", f"M{int(w[1], 16):x},4:" + int(w[2], 0).to_bytes(4, "little").hex(), "D"):
                g.sendall(f"${c}#{sum(c.encode()) & 255:02x}".encode()); g.recv(4096); g.sendall(b"+")
            g.close(); app.monitor("gdbserver none"); app.monitor("cont")
        elif w[0] == "usb": app.insert_usb(w[1])
        elif w[0] == "tap": app._touch_px = (int(w[1]), int(w[2])); time.sleep(float(w[3])); app._touch_px = None
        elif w[0] == "key": app.st.held.add(w[1]); time.sleep(0.15); app.st.held.discard(w[1])
        elif w[0] == "rot": app.rotary_step(int(w[1]))
        elif w[0] == "shot":
            from PIL import Image
            with app.rfb.lock: Image.fromarray(app.rfb.fb[:480, :800].copy()).save(w[1])
        else: break
        print("=", o, flush=True)
    on.clear(); app.close()


def main():
    os.makedirs(OUT, exist_ok=True)
    s = {l.split()[2].lstrip("_"): int(l.split()[0], 16) for l in open("build/doubles/db.syms")}
    D = []
    for n in (1, 2):
        D.append(subprocess.Popen([sys.executable, __file__, "--deck", str(n)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=open(f"{OUT}/deck{n}.err", "w"), text=True, bufsize=1))
        time.sleep(2)

    def ask(d, c):
        D[d].stdin.write(c + "\n"); D[d].stdin.flush()
        while True:
            l = D[d].stdout.readline()
            if not l: raise SystemExit(f"deck {d + 1} died")
            if l.startswith("= "): return l.split()[1:]

    def r(d, *a):
        v = ask(d, "r " + " ".join(hex(x) for x in a)); return [None if x == "None" else int(x) for x in v[1:]]
    r1 = lambda d, a: r(d, a)[0]
    shot = lambda d, n: ask(d, f"shot {OUT}/{n}_deck{d + 1}.png")
    ok = True

    def chk(g, t):
        nonlocal ok; ok &= bool(g); print("  ok  " if g else "FAIL  ", t, flush=True)
    LID, LEN, POS, MODEW, MNT = 0x09D246D0, 0x0BA3C050, 0x0C0E6D20, 0x0BA371D4, 0x0A8BE6A8
    try:
        for d in D:
            while "READY" not in (l := d.stdout.readline()):
                if not l: raise SystemExit("a deck did not start")
        t = time.time(); ask(0, f"usb {STICK}")
        while time.time() - t < 200:
            time.sleep(2); me = [r1(d, 0x0A8BE5E8) for d in (0, 1)]
            if all(me) and me[0] != me[1] and r1(1, MNT + me[0] * 0x3FC + 3 * 0xA4 + 8) == 2: break
        chk(me and me[0] != me[1], f"players {me}; deck 2 sees deck 1's stick after {time.time() - t:.0f} s")
        ask(0, "tap 52 278 0.3"); time.sleep(3); shot(0, "usb")
        ask(0, "rot 1"); time.sleep(.5); ask(0, "rot 1"); time.sleep(.5); ask(0, "key RotaryPush"); time.sleep(3); shot(0, "tracks")
        for _ in range(3): ask(0, "rot 1"); time.sleep(.4)
        ask(0, "key RotaryPush"); t = time.time()
        while time.time() - t < 40 and not (r1(0, LEN) or 0): time.sleep(.5)
        time.sleep(4); shot(0, "loaded")
        if not (r1(0, 0x0A8D0150 + 0x88) >> 8 & 0x40): ask(0, "key PlayPause"); time.sleep(2)
        a, b = r(0, POS)[0], (time.sleep(2), r(0, POS)[0])[1]
        chk(b > a, f"deck 1 plays track {r1(0, LID)}: {a} -> {b} ms"); time.sleep(6)
        if os.environ.get("SNIP"): exec(open(os.environ["SNIP"]).read(), dict(globals(), **locals())); return 0     # try things out
        print("   deck 2 before:", r(1, LID, LEN, s["db_state"], s["db_why"], s["pm_peer"]), flush=True)
        if os.environ.get("AUTOCUE"): ask(1, "tap 225 367 1.6"); time.sleep(1.5); shot(1, "autocue")
        ask(1, "tap 675 367 1.4"); t = time.time(); prev = None; went = not os.environ.get("JUMP")
        while time.time() - t < 70:
            v = r(1, s["db_state"], s["db_why"], LID, LEN, s["db_nb"], s["db_err"])
            if v[:3] != prev: print(f"   {time.time() - t:5.1f} s state/why/track/len/beat/lead {v}", flush=True); prev = v[:3]
            if v[0] == 6 and not went: went = True; ask(0, "key TrackRev"); print("         deck 1 goes back to the start of the track", flush=True)
            if v[0] == 0 and time.time() - t > 2: break
            time.sleep(.2)
        chk(v[1] == 1 and v[2] == r1(0, LID), "deck 2 loaded deck 1's track over LINK and ran in")
        time.sleep(2); ds = []
        for i in range(12):
            a0 = ask(0, f"r {POS:#x}"); b0 = ask(1, f"r {POS:#x}"); a1 = ask(0, f"r {POS:#x}")
            ta, tb, tc = float(a0[0]), float(b0[0]), float(a1[0]); pa = int(a0[1]) + (int(a1[1]) - int(a0[1])) * (tb - ta) / max(tc - ta, 1e-6)
            ds.append(int(b0[1]) - pa); time.sleep(.25)
        ds.sort(); d = ds[len(ds) // 2]
        chk(abs(d) < 80, f"deck 2 is {d:+.0f} ms from deck 1 (readings {ds[0]:+.0f} .. {ds[-1]:+.0f})")
        for q in (0, 1): shot(q, "end")
        print("   SYNC on deck 2:", r1(1, 0x0B6C4010), "QUANTIZE:", r1(1, 0x0C0E6B5C), "runs/done/key-to-sound ms/landed wrong:", r(1, s["db_runs"], s["db_done"], s["db_lat"], s["db_miss"]))
    finally:
        for d in D:
            try: d.stdin.write("q\n"); d.stdin.flush(); d.wait(8)
            except Exception: d.kill()
    print("RESULT:", "PASS" if ok else "FAIL"); return not ok


if __name__ == "__main__":
    sys.exit(child(int(sys.argv[2])) if "--deck" in sys.argv else main())
