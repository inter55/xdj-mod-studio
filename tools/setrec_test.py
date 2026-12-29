#!/usr/bin/env python3
"""setrec_test.py prep | run -- EMULATOR, real audio chip: the set recorder
(tools/setrec) logs a scripted bit of DJing onto the emulated stick.

prep (once, ~2 min): cache/setrec_stick = APFS clone of the library + XDJMODS,
     cache/setrec_playing.pkl = all mods in, a track playing.
run: play, two beat jumps, MASTER TEMPO, tempo, key, pause, play, next track.
     Compares the log with what the deck's own position word did, and leaves
     build/setrec/{test.log, truth.npz} for the project test."""
import os, subprocess, sys                                            # noqa: E401
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ["XDJ_DECK_SOUND"] = "0"; os.environ.setdefault("XDJ_PLAY", "1")
import numpy as np                       # noqa: E402
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
SNAP, STICK, LIB = "cache/setrec_playing.pkl", "cache/setrec_stick", os.path.expanduser("~/Downloads/Rekordbox stuff")
SNAPS = {"": SNAP, "mp3": "cache/setrec_mp3.pkl"}; LOG, TRUTH = "build/setrec/test%s.log", "build/setrec/truth%s.npz"
TOUCH, TICK, SYS, POSL = 0x08D5278C, 0x08D79160, 0x0B704A80, 0x0C0E6D18


def syms(d="build/setrec"): return {p[2].lstrip("_"): int(p[0], 16) for p in map(str.split, open(f"{d}/sr.syms"))}


def install(mem, on=1, d="build/setrec"):
    s = syms(d); img = open(f"{d}/sr.bin", "rb").read()
    assert not any(mem.r32(a) for a in range(s["sr_touch_entry"], s["end"], 4)), "recorder area not empty"
    for i, b in enumerate(img): mem.w8(s["sr_touch_entry"] + i, b)
    mem.w32(s["sr_on"], on)
    for pool, prev, ent in ((TOUCH, "sr_prev_touch", "sr_touch_entry"), (TICK, "sr_prev_tick", "sr_tick_entry")):
        mem.w32(s[prev], mem.r32(pool)); mem.w32(pool, s[ent])
    return s


def fat_file(disk, path):
    """a file off the emulated stick (FAT32, what the deck wrote included), None = not there"""
    import struct
    rd = lambda a, n: bytes(disk.read(a, n))                          # noqa: E731
    p0 = struct.unpack_from("<I", rd(0, 1), 446 + 8)[0]; b = rd(p0, 1)
    spc, rsv, nf, fs = b[13], *struct.unpack_from("<HB", b, 14), struct.unpack_from("<I", b, 36)[0]
    data, clu = p0 + rsv + nf * fs, struct.unpack_from("<I", b, 44)[0]

    def chain(c):
        out = b""
        while 2 <= c < 0x0FFFFFF8:
            out += rd(data + (c - 2) * spc, spc)
            c = struct.unpack_from("<I", rd(p0 + rsv + c // 128, 1), c % 128 * 4)[0] & 0x0FFFFFFF
        return out
    size = None
    for part in path.upper().split("/"):
        n, _, x = part.partition("."); want = n.ljust(8).encode() + x.ljust(3).encode(); d = chain(clu)
        for i in range(0, len(d), 32):
            if d[i:i + 11] == want and d[i + 11] != 15:
                clu = struct.unpack_from("<H", d, i + 20)[0] << 16 | struct.unpack_from("<H", d, i + 26)[0]; size = struct.unpack_from("<I", d, i + 28)[0]; break
        else:
            return None
    return chain(clu)[:size] if size else b""


def prep(kind=""):
    from emu.usbdisk import FolderDisk
    import repro_freeze as RF, trackfilter as TF                      # noqa: E401
    if not os.path.isdir(STICK):
        os.mkdir(STICK); subprocess.run(["cp", "-cR", LIB + "/.", STICK], check=True)
    os.makedirs(STICK + "/XDJMODS", exist_ok=True); open(STICK + "/XDJMODS/README.TXT", "w").write("test\n")
    m = Machine.load("build/review_1110/tl_before.pkl"); mem = m.mem; u = mem.dev.usb
    u.unplug(); u.stick.disk = FolderDisk(os.path.abspath(STICK)); m.cpu.run(limit=1_800_000_000)

    def key(k, n):
        for keys, t in (([k], 12e6), ([], n)): mem.dev.panel_frame = panl.build_frame(keys=keys); m.cpu.run(limit=int(t))

    def turn(n):
        for _ in range(n): mem.w16(panl.ROTARY_COUNTER, (mem.r16(panl.ROTARY_COUNTER) + 1) & 0xFFFF); m.cpu.run(limit=8_000_000)
        m.cpu.run(limit=20_000_000)
    RF.install(m, {"core", "pads", "hc", "stems", "touchfx", "titlekey"})
    key("DevUSB", 300e6); turn(2); key("RotaryPush", 200e6)
    assert len(TF.rows(mem)[0]) == 263
    if kind == "mp3":                                                 # the nearest MP3 further down the list
        from studio import stickcheck as K
        mp3 = {t.id for t in K._pdb(STICK).tracks if t.file_path.lower().endswith(".mp3") and t.duration < 400}; ids = TF.rows(mem)[0]
        n = next(i for i, t in enumerate(ids) if t in mp3); print("row", n, ids[n]); turn(n)
    key("RotaryPush", 900e6); assert mem.r32(0x0BA3C050) > 40000, "nothing loaded"
    key("DevUSB", 60e6); SNAP = SNAPS[kind]; m.save(SNAP); print("saved", SNAP, "id", mem.r32(0x09D246D0), "pos", mem.r32(POSL), "DSP", mem.dev.dspemu.state_word() if hasattr(mem.dev.dspemu, "state_word") else "")


class Rig:
    """the playing deck with the recorder in, its clock counted from the sound that comes out"""
    CLK = 0x098A7FF0                                                  # a free word behind the module

    def __init__(self, kind=""):
        d = f"/tmp/sr_test_{os.getpid()}"
        subprocess.run(["sh", "tools/setrec/build.sh"], check=True, stdout=subprocess.DEVNULL, env={**os.environ, "SR_OUT": d, "SR_CFLAGS": f"-DSYS_MS={self.CLK:#x}u -DFLUSH_MS=3000u"})
        self.spd = None; self.m = Machine.load(SNAPS[kind]); self.mem = self.m.mem; self.out, self.n, self.truth, self.keys = [], 44100, [], ()
        self.dsp = self.mem.dev.dspemu; self.dsp.asp1.out.clear()
        self.mem.w32(self.CLK, 1000); self.s = install(self.mem, d=d)

    def run(self, ms, keys=(), touch=None):
        end = self.n + int(ms * 44.1); guard = 0
        while self.n < end and guard < 4000:
            if self.spd:                                              # the speed held by hand (this emulator has no tempo slider)
                self.mem.w32(0x0B6C2C50, int(self.spd * (1 << 20))); self.mem.w32(0x09D24DC8, int(self.spd * (1 << 20)))
            self.mem.dev.panel_frame = panl.build_frame(keys=list(keys), touch=touch); self.m.cpu.run(limit=1_000_000); guard += 1
            o = self.dsp.asp1.out; k = len(o) // 2 * 2; self.out.append(np.array(o[:k], dtype=np.uint32)); del o[:k]; self.n += k // 2
            self.mem.w32(self.CLK, self.n * 10 // 441)
            self.truth.append((self.n * 10 // 441, self.mem.r32(POSL), self.mem.r32(0x09D246D0), self.mem.r32(0x0B6C2C50)))
        assert guard < 4000, "no sound comes out"

    def tap(self, x, y, hold=60, after=150): self.run(hold, touch=(x, y)); self.run(after)
    def v(self, n): return self.mem.r32(self.s[n])


def run(kind=""):
    import perform_pads as PP
    r = Rig(kind); tab = lambda i: (PP.TAB_X + PP.TAB_W // 2, PP.TAB_Y[i] + 7)          # noqa: E731
    r.run(1500)
    r.tap(709, 37, after=400); r.tap(*tab(1))
    if kind:                                                          # a loop, the speed moving, MASTER TEMPO
        r.run(500); r.tap(159 + 84, 180, after=1900); r.run(60, ["LoopReloopExit"] if "LoopReloopExit" in panl.BUTTONS else ["ReloopExit"]); r.run(1200)
        r.mem.w16(0x08D36B34, 0x0009)                                 # (the deck's own writer of the speed, off)
        for v in np.linspace(1, 1.05, 12): r.spd = float(v); r.run(120)
        r.run(2500); r.run(60, ["MasterTempo"]); r.run(2500); r.spd = .97; r.run(2500)
    else:
        pads = [(x + w // 2, 264) for x, w in ((116, 60), (200, 60), (284, 60), (368, 60), (452, 60), (536, 60))]
        r.tap(*pads[5], after=1500); r.tap(*pads[3], after=1200)                       # two jumps on
        r.run(60, ["MasterTempo"]); r.run(600)
        r.run(60, ["PlayPause"]); r.run(700); r.run(60, ["PlayPause"]); r.run(1500)
        r.run(60, ["TrackFwd"]); r.run(5000)
    r.mem.w32(r.s["sr_on"], 1); r.run(3500)
    log = fat_file(r.mem.dev.usb.stick.disk, "XDJMODS/SET.LOG")
    print({n: r.v(n) for n in ("sr_state", "sr_n", "sr_bytes", "sr_writes", "sr_fail", "sr_worst")}, "file", log and len(log), "dsp error", self_err(r))
    assert log, "no log on the stick"
    open(LOG % kind, "wb").write(log); w = np.concatenate(r.out).view(np.int32).reshape(-1, 2)
    np.savez_compressed(TRUTH % kind, t=np.array(r.truth), audio=(w >> 16).astype(np.int16)); return r


def compare(kind="", log=print):
    """the project's own deck file against the sound the emulated deck really made -> [(s, lag ms, likeness)]"""
    import setlog as L, tempfile                                      # noqa: E401
    z = np.load(TRUTH % kind); au = z["audio"].astype(np.float32) / 32768
    with tempfile.TemporaryDirectory() as t:
        cs, pl, bpm, T0 = L.make(open(LOG % kind, "rb").read(), STICK, t + "/set", log=lambda *a: None)
        y = L.decode_wav(t + "/set/Deck 1.wav").mean(1)
    a, off, N, w, out, mt = au.mean(1), int((1 - T0) * 44100), 8820, 3000, [], []
    for c in cs:
        for u in np.arange(c.start + .1, c.end - .25, .4):
            i = int((u - 1) * 44100); seg = a[i:i + N]; ref = y[i + off - w:i + off + N + w]
            if len(ref) < N + 2 * w or np.abs(seg).max() < .01: continue
            r = np.correlate(ref, seg, "valid") / (np.sqrt(np.convolve(ref ** 2, np.ones(N), "valid") * (seg ** 2).sum()) + 1e-9); k = int(r.argmax())
            if c.mt and abs(c.knots[0][2] - 1) > .002:                # two stretchers never give the same samples: their loudness, 1.6 s of it
                if u + 1.8 > c.end or u - c.start < .3: continue
                n2 = 70560; rf = y[i + off - 60 * 44:i + off + n2 + 60 * 44]
                if len(rf) == n2 + 120 * 44: mt.append((u, L.lag_of(a[i:i + n2], rf)))
                continue
            out.append((u, (k - w) / 44.1, float(r[k])))
        log(f"  {c.start:7.3f}..{c.end:7.3f} {c.track['title'][:20]!r} x{c.knots[0][2]:.4f}{' MT' if c.mt else ''}: " + " ".join(f"{l:+.1f}ms/{q:.3f}" for u, l, q in out if c.start <= u < c.end))
    return out, mt


def linked(stock):
    """a second deck in the packets, its clock 23 s + 80 ppm off ours, every packet 2..30 ms late each way: loads
    track 120, plays, jumps on, loops, shifts the key, stops -> is that what the project says, and when?"""
    import setlog as L                                                # noqa: E401
    r = Rig(); mem = r.mem; REC = lambda p, o: 0x0A8D0150 + p * 0x11C + o; g = L.grid(L.library(STICK)[120]["anlz"]); rnd = np.random.default_rng(int(os.environ.get('SEED', 5)))      # noqa: E731
    mem.w32(r.s["sr_on"], 1); mem.w32(0x0A8BE5E8, 1); t0 = r.n / 44.1; nxt, cnt, sent, best, way, tx, q = 0, 0, 0, None, [], [], []
    for i, ch in enumerate(b"XDJ-700"): mem.w8(REC(2, 0x0B) + i, ch)
    clk = lambda now: int((now + t0) * 1.00008 + 23456)                                     # noqa: E731  the other deck's
    J, LI, LO, IN, LEN, K, END = 4000, 5200, 7330, 0, 500, 6000, 9600                       # jump, loop pressed / left, key, stop (ms)
    chk = lambda b, t: (lambda x: (x ^ x >> 8 ^ x >> 16 ^ x >> 24 ^ 0x5A) & 255)(b ^ t & 0xFFFF)            # noqa: E731

    def where(ms):                                                    # ms of the track at ms of the set, speed 1.02
        f = lambda a: 60000 + (a - 500) * 1.02 + (8000 if a > J else 0) if a > 500 else 60000                # noqa: E731
        i0 = f(LI)
        if ms <= LI: return f(ms)
        n = int((min(ms, LO) - LI) * 1.02 // LEN); return f(min(ms, END)) - n * LEN if ms > 0 else i0
    IN = where(LI); mark = [(500, "p"), (J, "p"), (LI, "l")] + [(LI + (k + 1) * LEN / 1.02, "p") for k in range(int((LO - LI) * 1.02 // LEN))] + [(K, "k"), (LO, "L"), (END, "p")]
    while (now := r.n / 44.1 - t0) < 13000:
        while mark and sorted(mark)[0][0] <= now:                     # what its own sr.c would queue, a moment after it happened
            mark.sort(); a, k = mark.pop(0); a += 4; T = clk(a); play = 500 < a < END
            if k == "p": q.append((1 << 28 | play << 27 | 1 << 26 | int(where(a)), T))
            elif k == "k": q.append((1 << 30 | 1 << 28 | 100 << 16, T))
            else: q += [(2 << 30 | (k == "l") << 28 | int(IN * .15), T), (3 << 30 | int(LEN * .15), T)]
        if now >= nxt:                                                # its packet: some 8 a second, on the wire for a while
            nxt = now + rnd.uniform(100, 140); cnt += 1; play = 500 < now < END; T = clk(now); w = where(now); ours = T % 1000 >= 500 and not stock
            if ours and q:
                b, T = q[0]; sent += 1
                if sent == 2: q.pop(0); sent = 0
            elif cnt % 4 == 0 and way: b = 1 << 30 | (100 if now > K else 0) << 16 | (min(way) & 0xFFFF)
            else: b = play << 27 | 1 << 26 | int(w)
            if ours is False: sent = 0
            n = sum(s <= w / 1000 for _, s in g); tx.append((now + 2 + rnd.exponential(6), cnt, play, n, (0x53 << 24 | chk(b, T) << 16 | T & 0xFFFF, b) if ours else (0, 0)))
        a = mem.r32(REC(0, 0x114)); b = mem.r32(REC(0, 0x118))        # ours goes over to it
        if a >> 24 == 0x53 and (a, b) != best:
            best = (a, b); assert (a >> 16 & 255) == chk(b, a) and b >> 29 & 1, "our own message is wrong"
            if not (b >> 28 & 1): way = way[-40:] + [(clk(now + 2 + rnd.exponential(6)) - a) & 0xFFFF]
        mem.w32(REC(0, 0xC8), int(now // 120))                        # (our packet counter: nothing is really sent here)
        while tx and tx[0][0] <= now:
            _, c, play, n, (a, b) = tx.pop(0)
            for o, v in ((0x2C, 120), (0x8C, int(1.02 * (1 << 20))), (0xA0, n), (0x114, a), (0x118, b), (0xC8, c)): mem.w32(REC(2, o), v)
            for o, v in ((0x28, 1), (0x29, 3), (0x89, 0x40 if play else 0), (0xA6, g[max(n - 1, 0)][0])): mem.w8(REC(2, o), v)
        r.run(4)
    r.run(3300); log = fat_file(mem.dev.usb.stick.disk, "XDJMODS/SET.LOG"); open(LOG % "link", "wb").write(log)
    cs, me = L.clips(L.sets(log)[-1]); L.resolve(cs, L.library(STICK)); two = [k for c in cs if c.player == 2 for k in (L.from_beats(c) if hasattr(c, "beats") else [c])]
    err = [1000 * c.at(t) - where(t * 1000 - t0) for c in two for t in np.linspace(c.start + .03, c.end - .03, 9) if t * 1000 - t0 < END - 20]
    if stock: err = [e for c in two for t in np.linspace(c.start + .1, c.end - .4, 5) if 700 < (m := t * 1000 - t0) < LI and abs(m - J) > 300 for e in [1000 * c.at(t) - where(m)]]
    got = [round(c.start * 1000 - t0, 1) for c in two] + [round(two[-1].end * 1000 - t0, 1)]; print(len(log), "bytes; cuts at", got, "keys", [c.key for c in two], "MT", {c.mt for c in two})
    print(f"off by (ms): middle {np.median(err):+.1f}, worst {max(err, key=abs):+.1f}, {len(err)} places")
    want = sorted([500, J, K, END] + [LI + (k + 1) * LEN / 1.02 for k in range(int((LO - LI) * 1.02 // LEN))])
    ok = max(map(abs, err)) < 45 and len(err) > 4 if stock else len(got) == len(want) and max(abs(a - b) for a, b in zip(got, want)) < 8 and max(map(abs, err)) < 6 and two[-1].key == 100 and {c.mt for c in two} == {1}
    if not stock: print("cuts off by", [round(a - b, 1) for a, b in zip(got, want)])
    ok = ok and {c.track["lib"]["id"] for c in two} == {120} and any(c.player == 0 for c in cs)
    print("RESULT:", "PASS" if ok else "FAIL")


def self_err(r): return getattr(r.dsp, "error", None) or getattr(r.dsp, "err", None)


if __name__ == "__main__":
    cmd, kind = (sys.argv + ["run"])[1], sys.argv[2] if len(sys.argv) > 2 else ""
    if cmd == "prep": prep(kind); sys.exit(0)
    if cmd == "link": linked(kind == "stock"); sys.exit(0)
    if cmd != "compare": run(kind)
    got, mt = compare(kind); lag = np.array([g[1] for g in got]); q = np.array([g[2] for g in got])
    print(f"{len(got)} places, off by {np.median(lag):+.1f} ms (the deck's own delay), spread {np.ptp(lag):.1f} ms, likeness {np.median(q):.4f}")
    d = 0
    if mt:                                                            # all the stretched places together: one peak
        a = sum(x for _, x in mt); k = int(a.argmax()); d = k - 60 - np.median(lag); rest = np.delete(a, range(max(0, k - 15), k + 16))
        each = [int(x.argmax()) - 60 - np.median(lag) for _, x in mt]
        print(f"stretched parts: {len(mt)} places, {d:+.1f} ms from the rest, peak {a[k] / len(mt):.2f} against {rest.max() / len(mt):.2f} elsewhere; one by one {np.round(each).astype(int).tolist()}")
        d = d if a[k] > 1.3 * rest.max() else 99                      # no clear peak = not measured
    print("RESULT:", "PASS" if abs(d) < 12 and len(got) > 15 and np.ptp(lag) < 6 and np.median(q) > .98 else "FAIL")
