#!/usr/bin/env python3
"""energy.py STICK [OUT] -- how much each track drives, 1 (calm) .. 15 (peak time),
from the analysis rekordbox already put on the stick (read only). SMART's ENERGY
button (tools/trackfilter) lists only tracks above / below the playing one.

A track's number = its place among YOUR tracks, not a fixed scale: how loud its
loud half is, how hard it hits (steps of the 150-per-second waveform) and its speed.
  energy_table(stick) -> (bytes, {track id: 1..15})
Table: {"ENRG", highest id, then 4 bits a track, low half first; 0 = not known}."""
import os
import struct
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, ".."), HERE]
import numpy as np                       # noqa: E402
HOME, MAXID = 0x098A8000, 0xFFE0        # behind the preset row; ends below 0x098B0000 (PWV7 slot)


def _sections(path):
    b = open(path, "rb").read()
    p = struct.unpack_from(">I", b, 4)[0]
    out = {}
    while p + 12 <= len(b):
        hl, tl = struct.unpack_from(">II", b, p + 4)
        if tl < 12:
            break
        out[b[p:p + 4]] = b[p + hl:p + tl]
        p += tl
    return out


def _feel(ext):
    """(level of the loud half, hits) or None"""
    s = _sections(ext)
    d = s.get(b"PWV5")
    if not d or len(d) < 3000:
        return None
    v = np.frombuffer(d[:len(d) // 2 * 2], ">u2")
    h = (v >> 2 & 31).astype(float)
    n = len(h) // 75 * 75
    if n < 1500 or h.max() < 2:
        return None
    r = h[:n].reshape(-1, 75)                              # half seconds
    lev = np.sort(r.mean(1))[len(r) // 2:].mean()
    up = np.maximum(np.diff(h[:n]), 0).reshape(-1)[:n - 75].reshape(-1, 1)
    hit = up[: len(up) // 75 * 75].reshape(-1, 75).sum(1)
    return lev, np.sort(hit)[len(hit) // 2:].mean()


def energy_table(stick):
    from studio import stickcheck as K
    db = K._pdb(stick)
    f = {}
    for t in db.tracks:
        a = (getattr(t, "analyze_path", "") or "").lstrip("/")
        if not a or not 0 < t.id <= MAXID:
            continue
        p = os.path.join(stick, os.path.splitext(a)[0] + ".EXT")
        try:
            x = _feel(p)
        except (OSError, struct.error, ValueError):
            x = None
        bpm = (getattr(t, "tempo", 0) or 0) / 100
        if x and bpm:
            while bpm < 85:
                bpm *= 2
            while bpm > 180:
                bpm /= 2
            f[t.id] = (*x, bpm)
    if len(f) < 8:                                         # too few to compare
        return b"", {}
    ids = sorted(f)
    m = np.array([f[i] for i in ids])
    rank = m.argsort(0).argsort(0) / (len(ids) - 1)        # 0..1 in each
    tot = rank @ np.array([.45, .3, .25])
    place = tot.argsort().argsort()
    lev = {i: 1 + int(q) * 15 // len(ids) for i, q in zip(ids, place)}
    top = max(ids)
    b = bytearray(top // 2 + 1)
    for i, e in lev.items():
        b[i >> 1] |= e << (4 * (i & 1))
    b += bytes(-len(b) % 4)
    return struct.pack("<4sI", b"ENRG", top) + bytes(b), lev


if __name__ == "__main__":
    data, lev = energy_table(sys.argv[1])
    if len(sys.argv) > 2:
        open(sys.argv[2], "wb").write(data)
    print(f"{len(lev)} tracks, {len(data)} bytes")
