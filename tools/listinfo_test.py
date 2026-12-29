#!/usr/bin/env python3
"""listinfo_test.py [classic|LOOK] -- BPM + key in the track list (tools/listinfo):
scrolls the real library in the emulator and compares every row's numbers with
the stick's own export.pdb (read here, independently); then the SORT pop-up, the
category list, MODS OFF. Needs cache/trackchange_list.pkl (viewengine_trackchange_test.py prep)."""
import os
import struct
import sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ["XDJ_DECK_SOUND"] = "0"
import numpy as np                           # noqa: E402
from emu.machine import Machine              # noqa: E402
from emu import panl                         # noqa: E402
from ghosttap_emu import fb_png              # noqa: E402
import listinfo                              # noqa: E402
import mysettings as MS                      # noqa: E402
LOOK = sys.argv[1] if len(sys.argv) > 1 else "classic"
bad = []


def chk(ok, what):
    print("  ok  " if ok else "FAIL  ", what, flush=True)
    if not ok: bad.append(what)


def tracks(path):
    """{title: [(BPM x 100, key name)]} straight from the file"""
    d = open(path, "rb").read(); L = struct.unpack_from("<I", d, 4)[0]
    tab = {struct.unpack_from("<I", d, 28 + 16 * i)[0]: struct.unpack_from("<4I", d, 28 + 16 * i)[2:] for i in range(struct.unpack_from("<I", d, 8)[0])}

    def s(o):
        b = d[o]
        if b & 1: return d[o + 1:o + (b >> 1)].decode("ascii", "replace")
        n = struct.unpack_from("<H", d, o + 1)[0]
        return d[o + 4:o + n].decode("utf-16le" if b == 0x90 else "ascii", "replace")

    def rows(t):
        pg, last = tab[t]
        while True:
            o = pg * L
            nxt, fl = struct.unpack_from("<I", d, o + 12)[0], d[o + 27]
            if not fl & 0x40:
                n = max(d[o + 24], struct.unpack_from("<H", d, o + 34)[0] if struct.unpack_from("<H", d, o + 34)[0] != 0x1FFF else 0)
                for i in range(n):
                    g = o + L - 36 * (i // 16)
                    if struct.unpack_from("<H", d, g - 4)[0] >> i % 16 & 1:
                        yield o + 40 + struct.unpack_from("<H", d, g - 6 - 2 * (i % 16))[0]
            if pg == last: return
            pg = nxt
    keys = {struct.unpack_from("<I", d, r)[0]: s(r + 8) for r in rows(5)}
    out = {}
    for r in rows(0):
        out.setdefault(s(r + struct.unpack_from("<H", d, r + 0x5E + 34)[0]), []).append(
            (struct.unpack_from("<I", d, r + 0x38)[0], keys.get(struct.unpack_from("<I", d, r + 0x20)[0], "")))
    return out


T = tracks("cache/trackchange_stick/PIONEER/rekordbox/export.pdb")
print(f"{sum(map(len, T.values()))} tracks in the library, {sum(1 for v in T.values() if len(set(v)) > 1)} names with different numbers")
MAJ = {n: i for i, n in enumerate("C C# D Eb E F F# G Ab A Bb B".split())}
MAJ.update({"Db": 1, "D#": 3, "Gb": 6, "G#": 8, "A#": 10, "Cb": 11, "E#": 5})


def num(k):
    """Camelot number as li.c keeps it"""
    k = k.strip()
    if not k: return 0
    if k[0].isdigit():
        n = int(k[:-1])
        return (2 * n - (k[-1] in "Aa")) | 32 if k[-1] in "ABab" else 2 * ((n + 6) % 12 + 1) - (k[-1] == "m")
    mi = k.endswith("m"); pc = MAJ[k[:-1] if mi else k]
    n = ((pc + 3 if mi else pc) * 7 + 7) % 12 + 1
    return 2 * n - mi


m = Machine.load("cache/trackchange_list.pkl"); mem = m.mem
s = listinfo.install(mem)
if LOOK != "classic":
    import emuinst
    emuinst.install(mem, LOOK)


def run(n, **k): mem.dev.panel_frame = panl.build_frame(**k); m.cpu.run(limit=int(n))
def rot(n, w=25e6):
    for _ in range(abs(n)):
        mem.w16(0x0B6C7B48, (mem.r16(0x0B6C7B48) + (1 if n > 0 else -1)) & 0xFFFF); run(w)
def shot(n): fb_png(m, f"screenshots/listinfo/{LOOK}_{n}.png")
def cnt(k): return mem.r32(s["li_" + k])
def names(): return ["".join(chr(mem.r16(0x0BA351CA + 0x220 * k + 2 * i)) for i in range(96)).split("\0")[0] for k in range(7)]


def find(t):
    h = 5381
    for c in t[:96]: h = (h * 33 + ord(c)) & 0xFFFFFFFF
    q = [mem.r32(s["li_n"] + 16 * i + 8) for i in range(512) if mem.r32(s["li_n"] + 16 * i) == h and mem.r32(s["li_n"] + 16 * i + 8)]
    return [(v & 0xFFFF, v >> 16 & 63) for v in q]


def layer_rows():
    """which of the 7 rows carry a coloured key box on the screen now"""
    import PIL.Image as I
    fb_png(m, f"screenshots/listinfo/{LOOK}_t.png"); a = np.asarray(I.open(f"screenshots/listinfo/{LOOK}_t.png").convert("RGB")).astype(int)
    b = a[106:316, 730:776].reshape(7, 30, 46, 3)[:, 5]                      # one line of each box, above the letters
    return [int(np.abs(r.max(1) - r.min(1)).min()) > 30 for r in b]


os.makedirs("screenshots/listinfo", exist_ok=True)
rot(8); rot(-8); run(60e6)
seen = wrong = missing = blank = 0
for page in range(8):
    ns, on = names(), layer_rows()
    for k, t in enumerate(ns):
        want = {(b, num(q)) for b, q in T.get(t, [])}
        got = set(find(t)); seen += 1
        if not want: print("   not in the library:", t); wrong += 1; continue
        if not got <= want: print("   WRONG", t, got, want); wrong += 1
        if len(want) == 1 and next(iter(want))[1] and not on[k]: print("   not shown:", repr(t), want); missing += 1
    if page == 1: shot("list")
    rot(8); run(40e6)
chk(seen == 56 and not wrong, f"{seen} rows compared with the library file, {wrong} wrong")
chk(not missing, f"every row with a key shows it ({missing} missing)")
chk(cnt("fail") == 0, f"database lookups: {cnt('rows')}, failed {cnt('fail')}")
run(12e6, keys=["MenuUtility"]); run(250e6); shot("sort")
d = cnt("drawn"); run(60e6); chk((LOOK not in ("classic", "3000") or not any(layer_rows())) and cnt("drawn") == d, "nothing drawn over the SORT pop-up")
rot(4); run(12e6, keys=["RotaryPush"]); run(300e6); shot("bpm"); chk(sum(layer_rows()) >= 5, "sorted by BPM: still there")
ms = mem.r32(0x0B704A80); run(100e6); chk(mem.r32(0x0B704A80) - ms > 300, "the deck runs on")
mem.w8(MS.MSOFF, 1); run(80e6); d = cnt("drawn"); run(30e6); chk((LOOK not in ("classic", "3000") or not any(layer_rows())) and cnt("drawn") == d, "MODS OFF: gone"); mem.w8(MS.MSOFF, 0); run(60e6)
run(12e6, keys=["Back"]); run(200e6); shot("top"); d = cnt("drawn"); run(40e6)
chk(cnt("drawn") == d, "categories: nothing"); print("   counters", {k: cnt(k) for k in ("rows", "fail", "hits", "miss", "drawn")})
# another stick numbers its keys differently: nothing of this one may stay (2026-12-28)
notes = lambda: sum(1 for i in range(512) if mem.r32(s["li_n"] + 16 * i + 8))
n0, k0 = notes(), sum(1 for i in range(128) if mem.r8(s["li_kcache"] + i)); mem.dev.usb.unplug()
for _ in range(40):
    run(20e6)
    if not mem.r32(0x0A8BE89C): break
run(40e6); chk(n0 and k0 and not notes() and not any(mem.r8(s["li_kcache"] + i) for i in range(128)), f"stick out: {n0} notes and {k0} keys forgotten ({notes()} left)")
print("RESULT:", "FAIL" if bad else "PASS"); sys.exit(bool(bad))
