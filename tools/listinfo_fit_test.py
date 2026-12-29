#!/usr/bin/env python3
"""listinfo_fit_test.py [classic|LOOK] -- the track list dims what does not mix
with the playing track (tools/listinfo/li.c key_fits / bpm_fits): (1) this deck
plays a track of its stick, (2) the linked deck plays one of OUR stick, (3) it
plays one of its own (BPM only), (4) nobody plays = all bright. The verdict per
row is worked out here from the library file and compared with the pixels."""
import os
import sys
LOOK = sys.argv[1] if len(sys.argv) > 1 else "classic"
sys.argv = [sys.argv[0], LOOK]
src = open("tools/listinfo_test.py").read().split("def layer_rows")[0]      # library reader, machine, helpers
exec(src)                                                               # noqa: S102
import PIL.Image as I
REC = 0x0A8D0150
os.makedirs("screenshots/listinfo", exist_ok=True)
d = open("cache/trackchange_stick/PIONEER/rekordbox/export.pdb", "rb").read()


def rec(p, play, bpm=0, src=0, tid=0):
    r = REC + p * 0x11C
    for o, v in ((0x28, src), (0x29, 3), (0x2A, 1), (0x89, 0x60 if play else 0)): mem.w8(r + o, v)
    mem.w32(r + 0x2C, tid); mem.w32(r + 0x8C, 0x100000); mem.w16(r + 0x90, bpm); mem.w16(r + 0x92, 0x8000)


def pixels():
    f = f"screenshots/listinfo/fit_{LOOK}.png"; fb_png(m, f)
    a = np.asarray(I.open(f).convert("RGB")).astype(int)
    o = []
    for k in range(7):
        r = a[106 + 30 * k:136 + 30 * k]
        o.append((np.abs(r[5, 732:774] - r[5, 660]).sum(1).mean(), np.abs(r[3:27, 662:724] - r[3:27, 660:661]).sum(2).max()))      # contrast with the row
    return o


def fits(ref, row, key=True):
    (rb, rk), (b, k) = ref, row
    okb = not b or any(abs(q - rb) * 100 <= rb * 6 for q in (b, 2 * b, b // 2))
    r, k = num(rk) & 31, num(k) & 31
    if not key or not r or not k: return okb, True
    dn = ((k + 1) // 2 - (r + 1) // 2) % 12
    return okb, dn in (0, 1, 11) if (k ^ r) & 1 == 0 else dn == 0


me = mem.r32(0x0A8BE5E8); print("this deck is player", me)
rot(8); rot(-8); run(60e6)
page = names(); base = pixels()
L_ = struct.unpack_from("<I", d, 4)[0]


def trackrows():
    tab = {struct.unpack_from("<I", d, 28 + 16 * i)[0]: struct.unpack_from("<4I", d, 28 + 16 * i)[2:] for i in range(struct.unpack_from("<I", d, 8)[0])}
    pg, last = tab[0]
    while True:
        o = pg * L_
        if not d[o + 27] & 0x40:
            n = max(d[o + 24], struct.unpack_from("<H", d, o + 34)[0] if struct.unpack_from("<H", d, o + 34)[0] != 0x1FFF else 0)
            for i in range(n):
                g = o + L_ - 36 * (i // 16)
                if struct.unpack_from("<H", d, g - 4)[0] >> i % 16 & 1:
                    r = o + 40 + struct.unpack_from("<H", d, g - 6 - 2 * (i % 16))[0]
                    q = d[r + struct.unpack_from("<H", d, r + 0x5E + 34)[0]:]
                    t = q[1:q[0] >> 1].decode("ascii", "replace") if q[0] & 1 else q[4:struct.unpack_from("<H", q, 1)[0]].decode("utf-16le" if q[0] == 0x90 else "ascii", "replace")
                    yield struct.unpack_from("<I", d, r + 0x48)[0], t
        if pg == last: return
        pg = struct.unpack_from("<I", d, o + 12)[0]


ALL = [(i, T[t][0]) for i, t in trackrows() if len(set(T.get(t, []))) == 1 and T[t][0][1] and T[t][0][0]]
# a playing track that some rows of this page fit and some do not
rows = [T[t][0] for t in page]
score = lambda r: min(sum(fits(r, q)[1] for q in rows), 7 - sum(fits(r, q)[1] for q in rows)) + min(sum(fits(r, q)[0] for q in rows), 7 - sum(fits(r, q)[0] for q in rows))
tid, ref = max(ALL, key=lambda x: score(x[1])); print("playing: track", tid, ref, "| page:", rows)


HOLD = {}
_run = run
def run(n, **k):                                                # the deck writes its own status anew all the time
    for _ in range(max(1, int(n / 1e6))):
        for a, v in HOLD.items(): mem.w8(a, v)
        _run(1e6, **k)


def verdict(what, key=True, ref=ref, none=False):
    rot(8); rot(-8); run(60e6)                                  # (the DB task answers when rows are fetched)
    now = pixels(); wrong = 0; dk = db = 0
    for q, a, b in zip(rows, now, base):
        fb_, fk = (True, True) if none else fits(ref, q, key)
        sk, sb = a[0] > .8 * b[0], a[1] > .8 * b[1]; dk += not sk; db += not sb
        if sk != fk or sb != fb_: wrong += 1; print("   row", q, "want bpm/key", fb_, fk, "seen", sb, sk, a, b)
    chk(not wrong, f"{what}: {dk} keys and {db} BPMs dimmed, {wrong} rows wrong")


mem.w32(0x09D246CC, 0x10300); mem.w32(0x09D246D0, tid); mem.w16(0x09D24692, ref[0]); HOLD[REC + 0x89] = 0x40; verdict("this deck plays")
I.open(f"screenshots/listinfo/fit_{LOOK}.png").save(f"screenshots/listinfo/fit_{LOOK}_own.png")
HOLD[REC + 0x89] = 0; mem.w32(0x09D246D0, 0); verdict("nobody plays", none=True)
o = 2 if me != 2 else 1
rec(o, 1, ref[0], me, tid); verdict("the linked deck plays a track of our stick")
rec(o, 1, ref[0], o, tid); verdict("it plays a track of its own", key=False)
print("RESULT:", "FAIL" if bad else "PASS"); sys.exit(bool(bad))
