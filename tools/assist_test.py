#!/usr/bin/env python3
"""assist_test.py [LOOK] -- EMULATOR, real audio chip, a track playing: the set
helpers (tools/assist). The overview is cut off so that "the music ends" 14 s in:
the warning counts down, the last full bar loops and keeps looping, EXIT leaves it
for good, SET TIME shows, and nothing happens with the options off or MODS OFF."""
import os, subprocess, sys                                           # noqa: E401
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
from ghosttap_emu import fb_png          # noqa: E402
FLUSH, TOUCH = 0x08C92E20, 0x08D5278C
LOOK = sys.argv[1] if len(sys.argv) > 1 else ""
PART = os.environ.get("PART", "")            # loop | off | mix: the parts, to run side by side


def syms(d="build/assist"): return {p[2].lstrip("_"): int(p[0], 16) for p in map(str.split, open(f"{d}/as.syms"))}


def install(mem, opts=31, d="build/assist"):
    s = syms(d)
    for i, b in enumerate(open(f"{d}/as.bin", "rb").read()): mem.w8(s["as_entry"] + i, b)
    for a in range((s["as_entry"] + os.path.getsize(f"{d}/as.bin") + 3) & ~3, s["end"], 4): mem.w32(a, 0)
    mem.w32(s["as_opts"], opts)
    for pool, prev, ent in ((FLUSH, "as_prev", "as_entry"), (TOUCH, "as_prev_touch", "as_touch_entry")):
        mem.w32(s[prev], mem.r32(pool)); mem.w32(pool, s[ent])
    return s


def main():
    d = f"/tmp/as_test_{os.getpid()}"
    subprocess.run(["sh", "tools/assist/build.sh"], check=True, stdout=subprocess.DEVNULL,
                   env={**os.environ, "AS_OUT": d, "AS_CFLAGS": "-DWARN_MS=6000 -DQUARTER_S=20u -DSTILL_MS=2000"})
    bad = []

    def chk(t, good):
        print(("  ok   " if good else "CHECK FAIL: ") + t, flush=True)
        if not good: bad.append(t)

    def fresh(opts):
        m = Machine.load("cache/emu_fxbig_playing.pkl"); mem = m.mem
        if LOOK:
            import emuinst
            emuinst.install(mem, LOOK, clock=False)
        s = install(mem, opts, d)
        ln = mem.r32(0x0BA3C050) * 20 // 3
        for i in range(400):
            if (i + 1) * ln / 400 > 14000: mem.w8(0x0BA3BCCC + 2 * i, 0)

        def run(n, keys=()):
            mem.dev.panel_frame = panl.build_frame(keys=list(keys)); m.cpu.run(limit=int(n))
        return m, mem, s, run
    pos = lambda: mem.r32(0x0C0E6D20)                                # noqa: E731
    msg = lambda: "" if not mem.r32(s["as_msg"]) else bytes(mem.r8(mem.r32(s["as_msg"]) + i) for i in range(20)).split(b"\0")[0].decode()   # noqa: E731
    if PART in ("", "loop"):
        m, mem, s, run = fresh(3)
        n = mem.r32(0x0BA3C05C); T = [(mem.r32(0x0BA3C060 + 8 * i), mem.r32(0x0BA3C064 + 8 * i)) for i in range(n)]
        seen, shot = [], 0
        for _ in range(400):
            run(1e7); x = msg()
            if x and (not seen or seen[-1][1] != x): seen.append((pos(), x))
            if x.startswith("ENDS") and not shot: shot = 1; run(4e7); fb_png(m, f"screenshots/assist_warn{LOOK}.png")
            if mem.r32(s["as_loops"]): break
        end, at = mem.r32(s["as_end"]), mem.r32(s["as_at"])
        print("   ", seen, "end", end, "loop from", at)
        ends = [(p, x) for p, x in seen if x.startswith("ENDS")]
        chk("warned, counting down in seconds", len(ends) >= 3 and all(abs((end - p) / 1000 - int(x[-2:])) < 1.6 for p, x in ends))
        want = [t for i, (t, b) in enumerate(T[:-4]) if b == 1 and T[i + 4][0] <= end][-1]
        chk(f"loop at the last full bar ({want})", at == want and mem.r32(s["as_loops"]) == 1)
        lo, hi = (mem.r32(0x0BA6D0E4 + 4 * k) * 20 / 3 for k in (1, 2)); chk(f"4 beats from there: {lo:.0f} .. {hi:.0f}", abs(lo - want) < 12 and abs(hi - T[[t for t, _ in T].index(want) + 4][0]) < 12)
        ps = []
        for _ in range(90): run(1e7); ps.append(pos())
        chk(f"keeps looping ({min(ps)} .. {max(ps)})", max(ps) <= hi + 60 and min(ps) >= lo - 60 and msg() == "LOOPING THE END" and any(b < a for a, b in zip(ps, ps[1:])))
        fb_png(m, f"screenshots/assist_loop{LOOK}.png")
        run(5e6, ["ReloopExit"])
        for _ in range(40):
            run(5e7)
            if pos() > hi + 150: break
        chk(f"EXIT leaves it for good ({pos()})", pos() > hi + 100 and mem.r32(s["as_loops"]) == 1 and not mem.r32(0x0BA6D0E4) & 8)
        chk(f"audio chip fine ({mem.dev.dspemu.error}), {m.exc_total} exceptions", mem.dev.dspemu.error is None)
    for opts, what in [x for x in ((4, "only SET TIME"), (0, "all off")) if PART in ("", "off")]:
        m, mem, s, run = fresh(opts); xs = set()
        for _ in range(260 if opts else 330): run(2e7 if not opts else 1e7); xs.add(msg()[:8])
        if opts: fb_png(m, f"screenshots/assist_time{LOOK}.png")
        chk(f"{what}: {sorted(xs)}, no loop", xs == ({"", "SET TIME"} if opts else {""}) and not mem.r32(s["as_loops"]))
    if PART in ("", "mix"):                       # rekordbox phrases -> the strip and MIX OUT IN n BARS
        import struct
        for scr in ((int(os.environ.get('SCR', 1)),)):
            m, mem, s, run = fresh(0); mem.w32(s["as_opts"], 0); run(2e7)
            n = mem.r32(0x0BA3C05C); T = [mem.r32(0x0BA3C060 + 8 * i) for i in range(n)]; now = sum(t <= pos() for t in T)
            o = now + 20; o += (1 - mem.r32(0x0BA3C064 + 8 * (o - 1))) % 4; ph = [(1, 1), (5, 2), (9, 3), (13, 5), (o, 6)]
            for i in range(400): mem.w8(0x0BA3BCCC + 2 * i, 20)
            ctx = mem.r32(0x09826BE4)                                            # (a new copy of the overview: the check that it is this track)
            for i in range(400): mem.w8(ctx + 0xD9C + 20 + i, min(31, mem.r8(0x0BA3BCCC + 2 * i)) | mem.r8(0x0BA3BCCC + 2 * i + 1) << 5)
            mem.w32(ctx + 0xD9C, 0x56415750); k = len(ph)
            body = bytearray(struct.pack(">H6sHHBx", 1, b"", n, 0, 0)) + b"".join(struct.pack(">HHH18x", i + 1, b, kd) for i, (b, kd) in enumerate(ph))
            M = bytes.fromhex("CBE1EEFAE5EEADEEE9D2E9EBE1E9F3E8E9F4E1")
            if scr: body = bytearray(x ^ ((M[i % 19] + k) & 255) for i, x in enumerate(body))
            sec = struct.pack(">4sIIIH", b"PSSI", 32, 18 + len(body), 24, k) + bytes(body)
            for i, x in enumerate(sec): mem.w8(0x0996E000 + i, x)
            x = ctx + 0x13B8; c = mem.r32(x)
            for i, w in enumerate((0, 0x49535350, len(sec), 0x0996E000)): mem.w32(x + 4 + 16 * c + 4 * i, w)
            mem.w32(x, c + 1); mem.w32(s["as_opts"], 24); seen, quiet = [], 0
            for j in range(600):
                run(1e7); q = msg()
                if q and (not seen or seen[-1][1] != q): seen.append((pos(), q))
                if len(seen) == 3 and not scr or len(seen) == 3 and LOOK: fb_png(m, f"screenshots/assist_mix{LOOK}.png")
                quiet = 0 if q else quiet + 1                                  # (a look in the middle of the module's own run sees nothing)
                if seen and quiet > 5 or pos() > T[o + 12]: break
            ln = mem.r32(0x0BA3C050) * 20 // 3; col = [mem.r8(s["as_pcol"] + i) for i in range(400)]; at = lambda b: min(399, T[b - 1] * 400 // ln)
            chk(f"{'scrambled' if scr else 'plain'}: {mem.r32(s['as_phn'])} phrases, the outro {mem.r32(s['as_out'])} (want {T[o - 1]}), colours {[col[min(399, at(b) + 1)] for b, _ in ph]}", mem.r32(s["as_phn"]) == k and mem.r32(s["as_out"]) == T[o - 1] and col[399 - 2] == 5 and col[at(o) + 1] == 5)
            print("   ", seen)
            if not seen: chk("a message", False); continue
            num = [int(q.split()[3]) for _, q in seen if " IN " in q]
            chk("counts the bars down to it, then NOW", num == list(range(num[0], 0, -1)) and num[0] >= 5 and seen[-1][1] == "MIX OUT NOW" and all(abs((T[o - 1] - p) / (T[o - 1] - T[o - 5]) - n_) < .35 for (p, q), n_ in list(zip(seen, num))[1:]))
    print("RESULT:", "FAIL" if bad else "PASS"); return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
