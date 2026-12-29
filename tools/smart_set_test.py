#!/usr/bin/env python3
"""smart_set_test.py [classic|LOOK] -- EMULATOR, the user's library: the SMART and
MY SET buttons in a track list's title bar (tools/trackfilter). Three tracks run
on the linked deck (and one on this one) -> MY SET holds them, in order, with
the library's names, BPM and keys; SMART = only what mixes with what is playing,
best first, without what was played, and every shown row still loads itself."""
import os
import struct
import subprocess
import sys
LOOK = sys.argv[1] if len(sys.argv) > 1 else "classic"
os.environ["LOOK"] = "" if LOOK == "classic" else LOOK
os.environ["TF_CFLAGS"] = "-DSET_AFTER=600u"                       # (a minute of the deck's clock is hours here)
src = open("tools/trackfilter_screen_emu.py").read()
exec(src[:src.index("# hold the header button -> the screen")])   # noqa: S102
subprocess.run(["sh", "tools/listinfo/build.sh"], check=True, stdout=subprocess.DEVNULL)
import listinfo as LI                                              # noqa: E402
LI.install(mem)
PDB = os.path.expanduser("~/Downloads/Rekordbox stuff/PIONEER/rekordbox/export.pdb")
lib = {i: (r[0], 2 * r[1] - 1 if 1 <= r[1] <= 12 else 2 * (r[1] - 12) if r[1] else 0) for i, r in TF.library(PDB).items()}      # id -> (bpm x 100, key: nA = 2n - 1, nB = 2n)
REC, HOLD, SET = 0x0A8D0150, {}, 0x09966000
_run = run


def run(n, frame=None):                                         # (the deck writes its own status anew all the time)
    n = int(n)
    while n > 0:
        for a, x in HOLD.items(): mem.w8(a, x)
        _run(min(n, 1_000_000), frame); n -= 1_000_000


def names(path):
    d = open(path, "rb").read(); L = struct.unpack_from("<I", d, 4)[0]
    tab = {struct.unpack_from("<I", d, 28 + 16 * i)[0]: struct.unpack_from("<4I", d, 28 + 16 * i)[2:] for i in range(struct.unpack_from("<I", d, 8)[0])}

    def st(o):
        b = d[o]
        if b & 1: return d[o + 1:o + (b >> 1)].decode("ascii", "replace")
        n = struct.unpack_from("<H", d, o + 1)[0]
        return d[o + 4:o + n].decode("utf-16le" if b == 0x90 else "ascii", "replace")

    def rows(t):
        pg, last = tab[t]
        while True:
            o = pg * L; nxt = struct.unpack_from("<I", d, o + 12)[0]
            if not d[o + 27] & 0x40:
                big = struct.unpack_from("<H", d, o + 34)[0]
                for i in range(max(d[o + 24], big if big != 0x1FFF else 0)):
                    g = o + L - 36 * (i // 16)
                    if struct.unpack_from("<H", d, g - 4)[0] >> i % 16 & 1: yield o + 40 + struct.unpack_from("<H", d, g - 6 - 2 * (i % 16))[0]
            if pg == last: return
            pg = nxt
    art = {}
    for r in rows(2):
        near = struct.unpack_from("<H", d, r)[0] & 4
        art[struct.unpack_from("<I", d, r + 4)[0]] = st(r + (struct.unpack_from("<H", d, r + 10)[0] if near else d[r + 9]))
    return {struct.unpack_from("<I", d, r + 0x48)[0]: (st(r + struct.unpack_from("<H", d, r + 0x5E + 34)[0]), art.get(struct.unpack_from("<I", d, r + 0x44)[0], "")) for r in rows(0)}


LOOK = LOOK or "classic"
nam, me = names(PDB), mem.r32(0x0A8BE5E8)
other = REC + (2 if me != 2 else 1) * 0x11C
shot = lambda n: fb_png(m, f"{OUT}/{LOOK}_{n}.png")               # noqa: E731


def link(tid):
    for o, x in ((0x28, me), (0x29, 3), (0x2A, 1), (0x89, 0x60)): HOLD[other + o] = x
    for i in range(4): HOLD[other + 0x2C + i] = tid >> 8 * i & 255
    mem.w32(other + 0x8C, 0x100000); mem.w16(other + 0x90, lib[tid][0]); mem.w16(other + 0x92, 0x8000)


def text(a, n): return "".join(chr(c) for c in iter(lambda i=iter(range(n)): mem.r8(a + next(i)), 0))
def relisted():
    for _ in range(120):
        run(10_000_000)
        if not v("tfs_relist") and v("tfs_relists") > r0: break
    run(60_000_000)


good = [i for i, r in lib.items() if r[1] and 12500 <= r[0] <= 12900 and nam[i][1]]
played = [good[0], good[7], next(i for i in good if lib[i][1] in (15, 16, 17, 18) and i not in (good[0], good[7]))]
for n, t in enumerate(played):
    link(t); t0 = mem.r32(0x0B704A80)
    while mem.r32(0x0B704A80) - t0 < 900: run(5_000_000)
chk(f"MY SET noted {v('set_n')} tracks: {[mem.r32(SET + 88 * i) for i in range(v('set_n'))]}", v("set_n") == 3 and [mem.r32(SET + 88 * i) for i in range(3)] == played)
now = played[-1]; rb, rk = lib[now][:2]; print("playing", now, nam[now], rb, rk)
shot("0_list")
# mixed with it before (tools/pairs.py): two tracks SMART would never list by itself
import pairs as PR                                               # noqa: E402
pair = [i for i, x in lib.items() if x[0] and i not in played and abs(x[0] - rb) > rb // 5 and abs(2 * x[0] - rb) > rb // 5 and abs(x[0] - 2 * rb) > rb // 5][:2]
tbl = struct.pack("<4s5I", b"PAIR", 4, now << 16 | pair[0], pair[0] << 16 | now, pair[1] << 16 | now, now << 16 | pair[1])
for i, x in enumerate(tbl): mem.w8(PR.HOME + i, x)
# SMART on
r0 = v("tfs_relists"); tap((593, 90)); chk("SMART pressed", v("tf_smart") == 1); relisted(); shot("1_smart")


from PIL import Image as _I                                      # noqa: E402
_im = _I.open(f"{OUT}/{LOOK}_1_smart.png").convert("RGB")
_h = [sum(_im.getpixel((x, y)) in ((255, 101, 98), (255, 101, 99), (198, 20, 49), (197, 20, 49), (255, 100, 99)) for x in range(660, 730) for y in range(108 + 30 * k, 134 + 30 * k)) for k in range(4)]
chk(f"a heart on the two you mixed before, not on the next ({_h})", _h[0] > 100 and _h[1] > 100 and _h[2] == _h[3] == 0)


def score(i):
    b, k = lib[i][:2]
    if i in pair and now == played[2] and i not in played: return 1
    if i in played or not b or not k: return 0
    d = min(abs(q - rb) * 1000 // rb + (5 if q != b else 0) for q in (b, 2 * b, b // 2))
    dn = ((k + 1) // 2 - (rk + 1) // 2) % 12
    fit = (dn == 0) if (k ^ rk) & 1 else dn in (0, 1, 11)
    return 0 if d > 60 or not fit else 2 + d + (0 if k == rk else 25)


def score_of(i, p):                                            # would p be listed while i plays?
    global rb, rk
    if p in played or p == i: return 0
    o = rb, rk; rb, rk = lib[i][:2]
    try: return score(p)
    finally: rb, rk = o


left = v("tf_left"); n = mem.r16(left + 2); rows = mem.r32(left + 0x4C); got = [mem.r32(rows + 20 * i) for i in range(n)]
want = {i for i in lib if score(i)}
chk(f"{n} rows, the library says {len(want)}", set(got) == want and n == len(want) > 3)
sc = [score(i) for i in got]; chk(f"best first: {sc[:12]}", sc == sorted(sc))
lg = [mem.r32(s["tf_log"] + 24 * i + 4) for i in range(8)]
res = [x for x in lg if x and x != left and 0x08000000 <= x < 0x10000000 and mem.r16(x + 2) >= n and 0x08000000 <= mem.r32(x + 0x4C) < 0x10000000]
def loads(x):
    p, q = mem.r32(x + 0x34), mem.r32(x + 0x4C)
    return [mem.r32(q + 20 * (mem.r16(p + 2 * i) if p else i)) for i in range(n)]
chk("every row loads the track it shows", any(loads(x) == got for x in res))
# another track plays -> a new list by itself
new = next(i for i in got if i != now and i not in pair); r0 = v("tfs_relists"); now = new; rb, rk = lib[new][:2]; link(new); relisted(); played.append(new)
left = v("tf_left"); n = mem.r16(left + 2); rows = mem.r32(left + 0x4C); got = [mem.r32(rows + 20 * i) for i in range(n)]
chk(f"next track playing: new list, {n} rows", v("tf_sid") == new and set(got) == {i for i in lib if score(i)}); shot("2_next")
r0 = v("tfs_relists"); tap((730, 90)); relisted(); chk(f"off: all {mem.r16(v('tf_left') + 2)} tracks", v("tf_smart") == 0 and mem.r16(v("tf_left") + 2) == len(lib))
# ENERGY: any -> more -> less -> any (tools/energy.py)
import energy as EN                                              # noqa: E402
et, lev = EN.energy_table(os.path.expanduser("~/Downloads/Rekordbox stuff"))
for i, x in enumerate(et): mem.w8(EN.HOME + i, x)
r0 = v("tfs_relists"); tap((593, 90)); relisted(); fits = {i for i in lib if score(i)}
chk(f"ENERGY is offered: playing {lev.get(now)}", v("tf_sen") == lev.get(now)); shot("5_energy")
for want_, nm in ((1, "more"), (2, "less"), (0, "any")):
    r0 = v("tfs_relists"); tap((620, 90)); relisted(); shot(f"5_{nm}")
    left = v("tf_left"); n = mem.r16(left + 2); rows = mem.r32(left + 0x4C); got = [mem.r32(rows + 20 * i) for i in range(n)]
    ok_ = {i for i in fits if want_ == 0 or (i in lev and (lev[i] > lev[now] if want_ == 1 else lev[i] < lev[now]))}
    chk(f"{nm}: {n} rows, energies {sorted(lev.get(i, 0) for i in got)[:12]}", v("tf_energy") == want_ and set(got) == ok_)
r0 = v("tfs_relists"); tap((730, 90)); relisted()
# nothing mixes: an empty list, and switching SMART off brings the tracks back (2026-12-29: it stayed empty)
odd = next(i for i, x in lib.items() if x[0] and x[1] and x[0] < 9500 and i not in played and not any(score_of(i, q) for q in lib))
link(odd); t0 = mem.r32(0x0B704A80)
while mem.r32(0x0B704A80) - t0 < 700: run(5_000_000)
r0 = v("tfs_relists"); tap((593, 90)); relisted(); n0 = mem.r16(v("tf_left") + 2)
r0 = v("tfs_relists"); tap((730, 90)); relisted(); chk(f"empty list ({n0}), off: all {mem.r16(v('tf_left') + 2)} tracks again", n0 == 0 and mem.r16(v("tf_left") + 2) == len(lib))
link(now); played.append(odd)
# MY SET
r0 = v("tfs_relists"); tap((503, 90)); chk("MY SET opens", v("tfs_mode") == 1 and v("tfs_tab") == 2); run(80_000_000)
for _ in range(60):
    if not v("tfs_relist"): break
    run(10_000_000)
run(40_000_000); shot("3_set")
rowsn = [(mem.r32(SET + 88 * i), text(SET + 88 * i + 16, 48), text(SET + 88 * i + 64, 24), mem.r16(SET + 88 * i + 8), mem.r8(SET + 88 * i + 10)) for i in range(v("set_n"))]
for r in rowsn: print("  ", r)
chk("names, artists, BPM and keys as in the library", len(rowsn) >= 3 and all(r[1] == nam[r[0]][0][:47] and r[2] == nam[r[0]][1][:23] and r[3] == lib[r[0]][0] and r[4] == lib[r[0]][1] for r in rowsn if r[1].isascii() and nam[r[0]][0].isascii()))
d0 = v("tfs_full"); run(60_000_000); print("  damaged lines", bin(v("tfs_dmg")), "stripped", v("tfs_stripped")); chk(f"stays put ({v('tfs_full') - d0} redraws)", v("tfs_full") - d0 <= 1)
tap((730, 22)); run(60_000_000); chk("CLOSE", v("tfs_mode") == 0); shot("4_closed")
from PIL import Image, ImageChops                                # noqa: E402
a, b = (Image.open(f"{OUT}/{LOOK}_{q}.png").convert("RGB") for q in ("0_list", "4_closed"))
box = [ImageChops.difference(a.crop(r), b.crop(r)).getbbox() for r in ((0, 0, 97, 330), (97, 0, 800, 56))]
chk(f"nothing of MY SET stays around the list {box}", all(q is None or (q[2] - q[0]) * (q[3] - q[1]) == 1 for q in box))
chk("no exceptions", m.exc_total == exc0 if "exc0" in globals() else True)
# every letter of the value cards must exist in Classic's number font (a missing one is skipped silently)
import re as _re                                                 # noqa: E402
_gv = _re.search(r'GV_chars\[\] = "([^"]*)"', open("tools/trackfilter/tfs_glyphs.h").read()).group(1)
chk("MY SET's cards: all letters exist in Classic", all(q in _gv for q in "0123456789hm-%"))
os.environ.pop("TF_CFLAGS")                                    # leave the real modules behind, not the test's
for q in ("trackfilter", "listinfo"): subprocess.run(["sh", f"tools/{q}/build.sh"], check=True, stdout=subprocess.DEVNULL)
print("RESULT:", "PASS" if ok else "FAIL"); sys.exit(not ok)
