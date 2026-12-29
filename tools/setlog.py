#!/usr/bin/env python3
"""setlog.py -- a recorded set (XDJMODS/SET.LOG, tools/setrec) as a DAW project.

    setlog.py list LOG                              the sets in the file
    setlog.py make LOG STICK OUTFOLDER [--set N] [--mix FILE]

OUTFOLDER gets: Deck 1.wav, Deck 2.wav .. (each deck alone, all starting at the same
moment: any DAW, Logic included), <name>.rpp (Reaper), <name>.als (Ableton Live, built on
the blank set of the Live that is installed here), tracklist.txt, Tracks/ (the music used).
A 700 has no mixer: no faders and no EQ in it.

Every stretch a deck played without a jump becomes one clip. Its position is a straight
line in time (a bent one where the tempo moved), laid through what the deck wrote down."""
import gzip
import os
import shutil
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import quoteattr
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
HEAD, TRACK, TEXT, POS, KEY, STEMS, FX, LOOP, BEAT, LOST, ME, PEER = range(1, 13)
FS, Q = 44100, float(1 << 20)
TOL = .035                              # s: further off the line than this = it jumped


class SetError(Exception):
    pass


# ------------------------------------------------------------------ the log --
def sets(raw):
    """the file -> one list of events per set: (ms, type, player, h, a, b)"""
    out = []
    for i in range(0, len(raw) // 16 * 16, 16):
        ms, t, pl, h, a, b = struct.unpack_from("<IBBHII", raw, i)
        if t == HEAD:
            if a != 0x31525358:
                raise SetError("not a set log")
            out.append([])
        if not 1 <= t <= 12 or pl > 4:
            raise SetError(f"the log is damaged at byte {i}")
        if not out:
            raise SetError("not a set log")
        out[-1].append((ms, t, pl, h, a, b))
    return out


class Clip:
    """one stretch: knots [(time s, position s, speed)], end time s"""
    def __init__(self, player, track, t, pos, spd, mt, key, stems):
        self.player, self.track, self.knots, self.end = player, track, [(t, pos, spd)], t
        self.mt, self.key, self.stems, self.pts = mt, key, stems, [(t, pos)]
        self.cont = None                                # ran straight on from this one (MASTER TEMPO, key, stems changed)
        self.wrap = None                                # came round a loop: (the clip before, out, in)

    def at(self, t):
        k = self.knots[0]
        for q in self.knots:
            if q[0] <= t:
                k = q
        return k[1] + (t - k[0]) * k[2]

    @property
    def start(self):
        return self.knots[0][0]

    def parts(self):
        """(t0, t1, pos0, speed) with one speed each"""
        ks = self.knots + [(self.end, 0, 0)]
        return [(a[0], b[0], a[1], a[2]) for a, b in zip(ks, ks[1:]) if b[0] - a[0] > 1e-4]

    def settle(self):
        """lay the line through all the points of it, not just the first (each is seen up to a screen frame late)"""
        ks, out, shift = self.knots, [], 0.
        for i, (t, p, s) in enumerate(ks):
            e = ks[i + 1][0] if i + 1 < len(ks) else 1e18
            q = [(a, b) for a, b in self.pts if t <= a < e]
            if i and out:
                a, b, c = out[-1]
                p = b + (t - a) * c
            if len(q) >= 3:
                x, y = np.array(q).T
                if x[-1] - x[0] > 20 and s:
                    s2 = np.polyfit(x, y, 1)[0]
                    if abs(s2 / s - 1) < .002:
                        s = s2
                off = float(np.percentile(y - (p + (x - t) * s), 90))     # seen late, never early
                if i == 0 or abs(off) > .012:
                    p += off
            out.append((t, p, s))
        self.knots = out


def one_clock(ev):
    """version 2 of the log: positions in ms, and what a linked deck says of itself carries the
    time on ITS clock. Every packet that came gives (when we got it - when it was true) = delay +
    the clocks' difference; the other deck sends back the same the other way round. The least late
    ones of a minute, both ways: half their sum is the delay, the rest the clocks (their drift too)."""
    if not ev or ev[0][3] < 2:
        return ev
    wrap = lambda x: (np.asarray(x, dtype=np.int64) + 32768) % 65536 - 32768        # noqa: E731
    out = [(ms, t, pl, h, a * .15 if t == POS else a, b) for ms, t, pl, h, a, b in ev if t != PEER]
    for pl in sorted({e[2] for e in ev if e[1] == PEER}):
        q = [e for e in ev if e[1] == PEER and e[2] == pl]
        ms, t16, w, sp = (np.array([e[k] for e in q], dtype=np.int64) for k in (0, 3, 4, 5))
        kind, evt = w >> 30, (w >> 28 & 1).astype(bool)
        u = (ms - t16) % 65536                                          # how late, + the clocks' difference
        live = ((kind == 0) & (w >> 27 & 1 == 1) & ~evt) | ((kind == 1) & ~evt)
        if not live.any():
            continue
        ref = u[live][0]
        u = ref + wrap(u - ref)
        bn = (ms - ms[0]) // 10000

        def least(val, ok):                                             # the smallest within a minute, for every packet
            m = np.full(bn[-1] + 1, 1 << 40, dtype=np.int64)
            np.minimum.at(m, bn[ok], val[ok])
            m = np.array([m[max(0, i - 6):i + 7].min() for i in range(len(m))])
            if (m >= 1 << 40).any():
                g = np.flatnonzero(m < 1 << 40)
                m = m[g[np.abs(np.arange(len(m))[:, None] - g).argmin(1)]] if len(g) else m
            return m[bn]
        lu = least(u, live)
        back = (kind == 1) & (w & 0xFFFF != 0xFFFF)
        lag = np.full(len(q), 3.)
        if back.any():
            d = -ref + wrap((w & 0xFFFF) + ref)
            x = (lu + least(d, back)) / 2.
            lag = np.where((x >= 0) & (x < 40), x, 3.)
        at = ms - (u - lu) - lag                                        # when it was true, on our clock
        seen, li = {}, None
        for i in range(len(q)):
            k, v, tt = int(kind[i]), int(w[i]) & ~(1 << 29), float(at[i])
            if ms[i] - seen.get((v, int(t16[i])), -1e9) < 3000:
                continue
            seen[(v, int(t16[i]))] = ms[i]
            if k == 0:
                out.append((tt, POS, pl, v >> 27 & 1 | (v >> 26 & 1) << 1, (v & 0x7FFFFF) * .15, int(sp[i]) & 0xFFFFFF))
            elif k == 1:
                c = v >> 16 & 0xFFF
                out.append((tt, KEY, pl, 0, (c - 4096 if c > 2047 else c) & 0xFFFFFFFF, 0))
            elif k == 2:
                li = (int(t16[i]), v)
            elif v & 0xFFFFF and li and li[0] == t16[i]:
                a = li[1] & 0xFFFFF
                out.append((tt, LOOP, pl, li[1] >> 28 & 1, a, a + (v & 0xFFFFF)))
    return sorted(out, key=lambda e: (e[0] - (60 if e[1] == TRACK and e[2] else 0), e[1] != HEAD))


def clips(ev):
    """the events of one set -> [Clip], {player: ..}. Player 0 = the deck that wrote it."""
    st, done, tr, old = {}, [], [], ev[0][3] < 2
    ev = one_clock(ev)
    me = next((a for ms, t, pl, h, a, b in reversed(ev) if t == ME), 0)      # this deck's player number

    def close(p, t):
        c = p["clip"]
        p["clip"] = None
        if c and t - c.start > .02:
            c.end = t
            done.append(c)
    for ms, t, pl, h, a, b in ev:
        if t in (HEAD, ME, LOST):
            continue
        p = st.setdefault(pl, {"track": None, "clip": None, "mt": 0, "key": 0, "stems": 0, "loop": None, "beat": None})
        s, c = ms / 1000., p["clip"]
        if c and p["loop"]:                             # inside a loop: every wrap is a cut, counted, not measured
            i0, i1 = p["loop"]
            while c and i1 - i0 > .005:
                k = c.knots[-1]
                w = k[0] + (i1 - k[1]) / k[2] if k[2] > .01 else 1e18
                if w > s or w <= c.start:
                    break
                c0 = c
                close(p, w)
                c = p["clip"] = Clip(pl, p["track"], w, i0, k[2], p["mt"], p["key"], p["stems"])
                c.wrap = (c0, i1, i0)
        if t == TRACK:
            close(p, s - (.25 if old else 0))
            tr.append((pl, p["track"]))
            p["track"] = {"id": a, "src": h & 255, "slot": h >> 8, "len": b / 150. if b > 1 else 0, "title": ""} if a or b else None
            p["loop"] = p["beat"] = None
        elif t == TEXT and p["track"]:
            p["track"]["title"] += struct.pack("<II", a, b).decode("utf-16le", "replace").split("\0")[0]
        elif t == LOOP:
            p["loop"] = (a / 150., b / 150.) if h and a < b < 0xF0000000 else None
        elif t in (KEY, STEMS):
            v = struct.unpack("<i", struct.pack("<I", a))[0]
            n = "key" if t == KEY else "stems"
            if v != p[n]:
                p[n] = v
                if c:
                    pos, k = c.at(s), c.knots[-1]
                    close(p, s)
                    p["clip"] = Clip(pl, p["track"], s, pos, k[2], p["mt"], p["key"], p["stems"])
                    p["clip"].cont = c
        elif t == POS and p["track"]:
            pos, spd, live, mt = a / 150., struct.unpack("<i", struct.pack("<I", b))[0] / Q, h & 1, h >> 1 & 1
            if not live or spd <= .01:
                if c:
                    k = c.knots[-1]
                    e = k[0] + (pos - k[1]) / k[2] if k[2] > .01 else s
                    close(p, min(max(e, c.start), s) if abs(e - s) < .5 else s)
            elif c and mt == p["mt"] and (abs(c.at(s) - pos) < TOL or p["loop"]):
                if abs(spd - c.knots[-1][2]) > 1e-5:
                    c.knots.append((s, c.at(s), spd))
                if not p["loop"]:
                    c.pts.append((s, pos))
            else:
                on = c and mt != p["mt"] and abs(c.at(s) - pos) < TOL and abs(spd - c.knots[-1][2]) < 1e-5
                close(p, s)
                p["clip"] = Clip(pl, p["track"], s, pos, spd, mt, p["key"], p["stems"])
                p["clip"].cont = c if on else None
            p["mt"] = mt
        elif t == BEAT and p["track"]:                  # a deck without the mod: beats only (filled in with its grid)
            p["track"].setdefault("beats", []).append((s, a, (b & 0xFFFFFF) / Q, h & 1, (b >> 24) / 1000.))
    last = ev[-1][0] / 1000.
    for pl, p in st.items():
        close(p, last)
    for c in sorted(done, key=lambda c: (c.player, c.start)):
        if c.wrap and len(c.pts) < 4:                   # exactly where the settled clip before it reaches the loop's end
            b, i1, i0 = c.wrap
            k = b.knots[-1]
            w = k[0] + (i1 - k[1]) / k[2]
            b.end, c.knots[0] = w, (w, i0, c.knots[0][2])
        elif c.cont and len(c.knots) == 1 and c.pts[-1][0] - c.pts[0][0] < 2 and c.cont.end - c.cont.start > c.end - c.start:
            c.knots[0] = (c.start, c.cont.at(c.start), c.knots[0][2])
        else:
            c.settle()
    tr += [(pl, p["track"]) for pl, p in st.items()]
    out = smooth([c for c in done if c.end - c.start > .02])
    for pl, t in tr:                                    # a deck without the mod: its place comes from the beats, once the track is known
        if t and t.get("beats") and not any(c.track is t for c in out):
            c = Clip(pl, t, t["beats"][0][0], 0, 1, 0, 0, 0)
            c.beats = t["beats"]
            out.append(c)
    return sorted(out, key=lambda c: c.start), me


def smooth(cs):
    """a blip of the position word, under 0.8 s and 90 ms, after which the music is exactly where it
    would have been: not a cut (loops and rolls are known from the deck's own loop, .wrap)"""
    out = []
    for pl in {c.player for c in cs}:
        q = sorted((c for c in cs if c.player == pl), key=lambda c: c.start)
        i = 0
        while i < len(q):
            a, j = q[i], i + 1
            while j < len(q) and q[j].start < a.end + .8 and q[j].track is a.track:
                c = q[j]
                if c.wrap or (c.mt, c.key, c.stems) != (a.mt, a.key, a.stems) or abs(c.at(c.start) - a.at(c.start)) > .09:
                    break
                if abs(c.at(c.start) - a.at(c.start)) < .012 and abs(c.knots[0][2] - a.knots[-1][2]) < 1e-4 and c.end - c.start > .8:
                    a.knots += c.knots[1:]
                    a.end = c.end
                    del q[i + 1:j + 1]
                    j = i + 1
                    continue
                j += 1
            out.append(a)
            i += 1
    return out


def from_beats(c):
    """beat numbers in packets some 8 times a second -> clips on the track's own grid. Every beat came after
    one packet and before the next: many such windows leave room for one line only"""
    g, out, run = [s for _, s in grid(c.track["lib"]["anlz"])], [], []

    def flush(end):
        if len(run) < 4:
            return
        s = float(np.median([r[2] for r in run]))
        x, y = np.array([r[0] for r in run]), np.array([r[1] for r in run])
        lo = y - x * s                                          # it was there already
        hi = np.array([b - (a - r[3]) * s for a, b, r in zip(x, y, run) if r[3]])           # .. and here not yet
        off = (float(np.percentile(lo, 95)) + float(np.percentile(hi, 5))) / 2 if len(hi) > 3 else float(np.percentile(lo, 95)) + .01
        off += .006 * s                                         # on the wire
        n = Clip(c.player, c.track, run[0][0], off + run[0][0] * s, s, 1, 0, 0)
        n.end = end
        out.append(n)
    for s, n, spd, live, gap in c.beats:
        if not 1 <= n <= len(g) or not live or spd < .05:
            flush(s)
            run = []
            continue
        if run and abs((g[n - 1] - run[-1][1]) - (s - run[-1][0]) * spd) > .3:
            flush(s)
            run = []
        run.append((s, g[n - 1], spd, gap))
    if run:
        flush(run[-1][0] + .3)
    return out


# ------------------------------------------------------------ the library --
def library(stick):
    from studio import stickcheck as K
    db = K._pdb(stick)
    art = {a.id: a.name for a in db.artists}
    return {t.id: {"id": t.id, "title": t.title or t.filename, "artist": art.get(t.artist_id) or "", "bpm": t.tempo / 100., "dur": t.duration,
                   "file": K._join(stick, t.file_path), "anlz": K._join(stick, t.analyze_path)} for t in db.tracks}


def grid(anlz):
    """[(beat in bar, seconds)] from the track's analysis"""
    try:
        d = open(anlz, "rb").read()
    except OSError:
        return []
    i = 28
    while i + 12 <= len(d):
        tag, hl, tl = struct.unpack_from(">4sII", d, i)
        if tag == b"PQTZ":
            n = struct.unpack_from(">I", d, i + 20)[0]
            return [(b, ms / 1000.) for b, _, ms in struct.iter_unpack(">HHI", d[i + hl:i + hl + 8 * n])]
        i += max(tl, 12)
    return []


def resolve(cs, lib):
    miss = {}
    for c in cs:
        t = c.track
        if "lib" in t:
            continue
        r = lib.get(t["id"])
        if r and t["len"] and abs(r["dur"] - t["len"]) > 2.5:
            r = None                                    # another stick's number
        if not r and t["title"]:                        # played from the folder view: by its name
            r = next((x for x in lib.values() if x["title"][:35] == t["title"][:35] and (not t["len"] or abs(x["dur"] - t["len"]) < 2.5)), None)
        if r and not os.path.exists(r["file"]):
            r = None
        t["lib"] = r
        if not r:
            miss[(t["id"], t["title"])] = 1
    return [m[1].strip() or f"track number {m[0]}" for m in miss]


# ------------------------------------------------------------------ sound --
def decode(path, _c={}):
    if path not in _c:
        _c.clear()
        p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "2", "-ar", str(FS), "-"], capture_output=True)
        if p.returncode or not p.stdout:
            raise SetError(f"cannot read {os.path.basename(path)}: {p.stderr.decode('utf-8', 'replace')[-200:]}")
        _c[path] = np.frombuffer(p.stdout, np.float32).reshape(-1, 2)
    return _c[path]


_W = None


def varispeed(x, pos, n, spd):
    """n samples from sample `pos` on at speed spd (pitch goes along), 32-point sinc"""
    global _W
    if abs(spd - 1) < 1e-7 and abs(pos - round(pos)) < .02:
        a = int(round(pos))
        return pad(x, a, n)
    H, R = 16, 512
    if _W is None:
        t = np.arange(-H + 1, H + 1)[None] - np.arange(R + 1)[:, None] / R
        _W = (np.sinc(t * .96) * .96 * np.kaiser(2 * H + 1, 8)[None, :-1] if 0 else np.sinc(t * .96) * .96 * np.i0(8 * np.sqrt(np.clip(1 - (t / H) ** 2, 0, 1))) / np.i0(8)).astype(np.float32)
        _W /= _W.sum(1, keepdims=True)
    out = np.empty((n, 2), np.float32)
    for i in range(0, n, 65536):
        p = pos + spd * np.arange(i, min(n, i + 65536))
        k = np.floor(p).astype(np.int64)
        w = _W[((p - k) * R + .5).astype(np.int64)]
        base = int(k[0]) - H + 1
        y = pad(x, base, int(k[-1]) - int(k[0]) + 2 * H)
        idx = (k - k[0])[:, None] + np.arange(2 * H)[None]
        out[i:i + len(p)] = np.einsum("ij,ijk->ik", w, y[idx])
    return out


def pad(x, a, n):
    y = np.zeros((n, 2), np.float32)
    lo, hi = max(a, 0), min(a + n, len(x))
    if hi > lo:
        y[lo - a:hi - a] = x[lo:hi]
    return y


def stretch(x, pos, n, spd, cents, tmp):
    """n samples from `pos` on at speed spd with the pitch kept (+ cents)"""
    if abs(spd - 1) < 1e-6 and not cents:
        return pad(x, int(round(pos)), n)
    pre = FS // 4                                       # let the stretcher settle in before the part we use
    src = pad(x, int(round(pos - pre * spd)), int((n + 2 * pre) * spd) + 1)
    a, b = os.path.join(tmp, "a.wav"), os.path.join(tmp, "b.wav")
    wav(a, src)
    if shutil.which("rubberband"):
        cmd = ["rubberband", "-q", "-3", "-T", repr(spd), "-p", repr(cents / 100.), a, b]
    else:
        r = 2 ** (cents / 1200.)
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", a, "-af", f"asetrate={FS * r:.3f},aresample={FS},atempo={spd / r:.8f}", b]
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode:
        raise SetError("time-stretch failed: " + p.stderr.decode("utf-8", "replace")[-200:])
    y = decode_wav(b)
    if cmd[0] == "ffmpeg":                              # atempo: some 12 ms late when it speeds music up, early when it slows it down
        pre += 500 if spd / r > 1 else -500             # (measured on real tracks against rubberband; clicks say something else)
    return pad(y, pre, n)


def wav(path, y, gain=1.):
    n = len(y) * 4
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 36 + n) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 2, FS, FS * 4, 4, 16) + b"data" + struct.pack("<I", n))
        for i in range(0, len(y), FS * 20):
            f.write(np.clip(np.rint(y[i:i + FS * 20] * (32767 * gain)), -32768, 32767).astype("<i2").tobytes())


def peak(y):
    return max((float(np.abs(y[i:i + FS * 20]).max()) for i in range(0, len(y), FS * 20)), default=0.)


def decode_wav(p):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-f", "f32le", "-ac", "2", "-ar", str(FS), "-"], capture_output=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2)


def render(cs, t0, t1, tmp, say=lambda f: None):
    out = np.memmap(os.path.join(tmp, f"deck{len(os.listdir(tmp))}.f32"), np.float32, "w+", shape=(int((t1 - t0) * FS) + FS, 2))   # on disk: a long set is gigabytes
    F = 132                                             # 3 ms from one stretch to the next
    order = sorted(cs, key=lambda c: c.track["lib"]["file"])
    for q, c in enumerate(order):
        x = decode(c.track["lib"]["file"])
        for a, b, pos, spd in c.parts():
            i0, n = int(round((a - t0) * FS)), int(round((b - t0) * FS)) - int(round((a - t0) * FS)) + F
            if n <= F:
                continue
            y = stretch(x, pos * FS, n, spd, c.key, tmp) if c.mt else varispeed(x, pos * FS, n, spd)
            y = np.array(y)
            r = np.linspace(0, 1, F, dtype=np.float32)[:, None]
            y[:F] *= r
            y[-F:] *= r[::-1]
            e = min(i0 + n, len(out))
            out[i0:e] += y[:e - i0]
        say((q + 1) / len(order))
    return out


# --------------------------------------------------------------- the DAWs --
def main_tempo(cs):
    w = {}
    for c in cs:
        for a, b, _, s in c.parts():
            k = round(c.track["lib"]["bpm"] * s, 2)
            w[k] = w.get(k, 0) + b - a
    return max(w, key=w.get) if w else 120.


def origin(cs, bpm):
    """time 0 of the project: a bar line of the first track with a grid, a bar or so before the music"""
    t0 = cs[0].start
    for c in cs:
        g = [s for b, s in grid(c.track["lib"]["anlz"]) if b == 1]
        a, b, pos, spd = c.parts()[0]
        d = next((s for s in g if s >= pos), None)
        if d is not None and spd > .1:
            bar = 240. / bpm
            x = a + (d - pos) / spd
            return x - bar * np.ceil((x - t0) / bar - 1e-9)
    return t0


def rpp(cs, players, bpm, T0, path, mix=None):
    L = [f'<REAPER_PROJECT 0.1 "7.0" 0', f"  TEMPO {bpm:.4f} 4 4"]

    def item(pos, n, off, rate, keep, semi, name, file):
        kind = {"mp3": "MP3", "flac": "FLAC"}.get(file.rsplit(".", 1)[-1].lower(), "WAVE")
        L.extend(["    <ITEM", f"      POSITION {pos:.6f}", f"      LENGTH {n:.6f}", "      FADEIN 1 0.003 0", "      FADEOUT 1 0.003 0", f"      NAME {quoteattr(name)}",
                  f"      SOFFS {off:.6f}", f"      PLAYRATE {rate:.8f} {int(keep)} {semi:.3f} -1", f"      <SOURCE {kind}", f"        FILE {quoteattr(file)}", "      >", "    >"])
    for pl, name in players:
        L.extend(["  <TRACK", f"    NAME {quoteattr(name)}"])
        for c in cs:
            if c.player == pl:
                for a, b, pos, spd in c.parts():
                    item(a - T0, b - a, pos, spd, c.mt, c.key / 100., label(c), c.track["rel"])
        L.append("  >")
    if mix:
        L.extend(["  <TRACK", '    NAME "Recording"'])
        off = max(0, T0 - mix[1]) / mix[3]
        item(max(0, mix[1] - T0), (mix[2] - off) * mix[3], off, 1 / mix[3], 0, 0, "Recording", mix[0])
        L.append("  >")
    L.append(">")
    open(path, "w", encoding="utf-8").write("\n".join(L) + "\n")


def label(c):
    r = c.track["lib"]
    return f"{r['artist']} - {r['title']}" if r["artist"] else r["title"]


def live_template():
    """the blank set inside an installed Ableton Live"""
    import glob
    pat = ["/Applications/Ableton Live*.app/Contents/App-Resources/Builtin/Templates/DefaultLiveSet.als",
           os.path.expanduser("~/Applications/Ableton Live*.app/Contents/App-Resources/Builtin/Templates/DefaultLiveSet.als"),
           os.path.join(os.environ.get("PROGRAMDATA", "C:/ProgramData"), "Ableton/Live*/Resources/Builtin/Templates/DefaultLiveSet.als")]
    f = sorted(x for p in pat for x in glob.glob(p))
    return f[-1] if f else None


CLIP = """<AudioClip Id="{id}" Time="{t}"><LomId Value="0"/><LomIdView Value="0"/><CurrentStart Value="{t}"/><CurrentEnd Value="{e}"/>
<Loop><LoopStart Value="0"/><LoopEnd Value="{n}"/><StartRelative Value="0"/><LoopOn Value="false"/><OutMarker Value="{n}"/><HiddenLoopStart Value="0"/><HiddenLoopEnd Value="{n}"/></Loop>
<Name Value={name}/><Annotation Value=""/><Color Value="{col}"/><LaunchMode Value="0"/><LaunchQuantisation Value="0"/>
<TimeSignature><TimeSignatures><RemoteableTimeSignature Id="0"><Numerator Value="4"/><Denominator Value="4"/><Time Value="0"/></RemoteableTimeSignature></TimeSignatures></TimeSignature>
<Envelopes><Envelopes/></Envelopes><ScrollerTimePreserver><LeftTime Value="0"/><RightTime Value="{n}"/></ScrollerTimePreserver>
<TimeSelection><AnchorTime Value="0"/><OtherTime Value="0"/></TimeSelection><Legato Value="false"/><Ram Value="false"/><GrooveSettings><GrooveId Value="-1"/></GrooveSettings>
<Disabled Value="false"/><VelocityAmount Value="0"/><FollowAction><FollowTime Value="4"/><IsLinked Value="true"/><LoopIterations Value="1"/><FollowActionA Value="4"/><FollowActionB Value="0"/>
<FollowChanceA Value="100"/><FollowChanceB Value="0"/><JumpIndexA Value="1"/><JumpIndexB Value="1"/><FollowActionEnabled Value="false"/></FollowAction>
<Grid><FixedNumerator Value="1"/><FixedDenominator Value="16"/><GridIntervalPixel Value="20"/><Ntoles Value="2"/><SnapToGrid Value="true"/><Fixed Value="false"/></Grid>
<FreezeStart Value="0"/><FreezeEnd Value="0"/><IsWarped Value="true"/><TakeId Value="-1"/><IsInKey Value="false"/><ScaleInformation><Root Value="0"/><Name Value="0"/></ScaleInformation>
<SampleRef><FileRef><RelativePathType Value="1"/><RelativePath Value={rel}/><Path Value={path}/><Type Value="1"/><LivePackName Value=""/><LivePackId Value=""/><OriginalFileSize Value="{size}"/><OriginalCrc Value="0"/></FileRef>
<LastModDate Value="{mod}"/><SourceContext/><SampleUsageHint Value="0"/><DefaultDuration Value="{dur}"/><DefaultSampleRate Value="{sr}"/><SamplesToAutoWarp Value="0"/></SampleRef>
<Onsets><UserOnsets/><HasUserOnsets Value="false"/></Onsets><WarpMode Value="{mode}"/><GranularityTones Value="30"/><GranularityTexture Value="65"/><FluctuationTexture Value="25"/>
<TransientResolution Value="6"/><TransientLoopMode Value="2"/><TransientEnvelope Value="100"/><ComplexProFormants Value="100"/><ComplexProEnvelope Value="128"/><Sync Value="true"/><HiQ Value="true"/><Fade Value="true"/>
<Fades><FadeInLength Value="0"/><FadeOutLength Value="0"/><ClipFadesAreInitialized Value="true"/><CrossfadeInState Value="0"/><FadeInCurveSkew Value="0"/><FadeInCurveSlope Value="0"/><FadeOutCurveSkew Value="0"/>
<FadeOutCurveSlope Value="0"/><IsDefaultFadeIn Value="true"/><IsDefaultFadeOut Value="true"/></Fades><PitchCoarse Value="{semi}"/><PitchFine Value="{fine}"/><SampleVolume Value="1"/>
<WarpMarkers>{warp}</WarpMarkers><SavedWarpMarkersForStretched/><MarkersGenerated Value="false"/><IsSongTempoLeader Value="false"/><AutoWarpPending Value="false"/><WasMuted Value="false"/></AudioClip>"""


def als(cs, players, bpm, T0, path, template, mix=None):
    root = ET.fromstring(gzip.open(template).read())
    live = root.find("LiveSet")
    tracks = live.find("Tracks")
    have = tracks.findall("AudioTrack")
    want = [(pl, name) for pl, name in players] + ([("mix", "Recording")] if mix else [])
    beat = lambda t: (t - T0) * bpm / 60.                # noqa: E731
    ids = [int(e.get("Id")) for e in root.iter() if (e.get("Id") or "").isdigit()]
    nxt = max(ids + [int(live.find("NextPointeeId").get("Value"))]) + 1
    base = have[0]
    keep = [t for t in tracks if t.tag == "ReturnTrack"]
    src = ET.tostring(base)
    for t in list(tracks):
        tracks.remove(t)
    cid = 0
    for i, (pl, name) in enumerate(want):
        t = ET.fromstring(src)
        remap = {}
        for e in t.iter():                               # every automation target needs a number of its own
            if e.tag in ("AutomationTarget", "ModulationTarget", "Pointee") or e.tag.endswith("ModulationTarget"):
                if e.get("Id"):
                    remap[e.get("Id")] = e.set("Id", str(nxt)) or nxt
                    nxt += 1
        t.set("Id", str(nxt))
        nxt += 1
        for k in ("EffectiveName", "UserName"):
            t.find("Name/" + k).set("Value", name)
        t.find("Color").set("Value", str((3, 9, 17, 22, 13)[i % 5]))
        ev = t.find("DeviceChain/MainSequencer/Sample/ArrangerAutomation/Events")

        def add(ts, te, knots, end, mode, cents, nm, file, dur, sr):
            nonlocal cid
            a, e = beat(ts), beat(te)
            mk = [(p, beat(x) - a) for x, p, _ in knots] + [(end, e - a)]
            warp = "".join(f'<WarpMarker Id="{j}" SecTime="{p:.9f}" BeatTime="{b:.9f}"/>' for j, (p, b) in enumerate(mk))
            semi = int(round(cents / 100.))
            full = os.path.join(os.path.dirname(os.path.abspath(path)), file)
            ev.append(ET.fromstring(CLIP.format(id=cid, t=f"{a:.9f}", e=f"{e:.9f}", n=f"{e - a:.9f}", name=quoteattr(nm), col=t.find("Color").get("Value"), rel=quoteattr(file), path=quoteattr(full),
                                                size=os.path.getsize(full), mod=int(os.path.getmtime(full)), dur=int(dur * sr), sr=sr, mode=mode, semi=semi, fine=int(round(cents - 100 * semi)), warp=warp)))
            cid += 1
        if pl == "mix":
            s, skip = max(mix[1], T0), max(0, T0 - mix[1]) / mix[3]
            add(s, mix[1] + mix[2] * mix[3], [(s, skip, 1)], mix[2], 3, 0, "Recording", mix[0], mix[2], FS)
        for c in cs:
            if c.player == pl:
                add(c.start, c.end, c.knots, c.at(c.end), 6 if c.mt else 3, c.key, label(c), c.track["rel"], c.track["lib"]["dur"], FS)
        tracks.append(t)
    for t in keep:
        tracks.append(t)
    live.find("NextPointeeId").set("Value", str(nxt + 1))
    tm = root.find("LiveSet/MainTrack/DeviceChain/Mixer/Tempo/Manual")
    tm.set("Value", f"{bpm:.4f}")
    for e in root.find("LiveSet/MainTrack").iter("FloatEvent"):      # the tempo's own line
        if 60 <= float(e.get("Value", 0)) <= 200 and e.get("Time", "").startswith("-6307"):
            e.set("Value", f"{bpm:.4f}")
    with open(path, "wb") as f, gzip.GzipFile(fileobj=f, mode="wb", mtime=0) as g:
        g.write(b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="utf-8"))


# ------------------------------------------------------------------- make --
def players_of(cs, me):
    ps = sorted({c.player for c in cs})
    return [(p, f"Deck {p or me or 1}") for p in ps]


def find_mix(mix, decks, t0):
    """where the recording of the mix starts and how fast its clock runs: its loudness, 100 values a second,
    against the decks' together, two minutes at a time. The pieces have to agree on one line: over a whole
    set two clocks drift apart by more than a beat, and music repeats itself -> (start, drift, how sure)"""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", mix, "-f", "f32le", "-ac", "1", "-ar", "8000", "-"], capture_output=True)
    x = np.frombuffer(r.stdout, np.float32)
    if len(x) < 8000 * 5:
        raise SetError("cannot read the recording of the mix")

    def env(y, hop):
        return np.sqrt((y[:len(y) // hop * hop].reshape(-1, hop) ** 2).mean(1))
    a = env(x, 80)
    b = sum(np.concatenate([env(np.asarray(d[i:i + 441 * 6000]).mean(1), 441) for i in range(0, len(d) // 441 * 441, 441 * 6000)]) ** 2 for d in decks) ** .5
    a, b = (np.diff(np.log1p(30 * q), prepend=0) for q in (a, b))
    W = min(12000, len(a))
    st = np.unique(np.linspace(0, len(a) - W, min(12, max(1, 2 * len(a) // W))).astype(int))
    n = 1 << int(np.ceil(np.log2(W + len(b))))
    fb, R, cand = np.fft.rfft(b, n), [], []
    for i in st:
        r = np.fft.irfft(fb * np.conj(np.fft.rfft(a[i:i + W], n)), n)
        r = np.roll(r / (r.std() + 1e-9), W)[:W + len(b)].astype(np.float32)        # r[k]: this piece starts at k - W of the decks
        r = np.maximum(np.maximum(r, np.roll(r, 1)), np.roll(r, -1))
        R.append(r)
        q = r.copy()
        for _ in range(12):
            k = int(q.argmax())
            cand.append(k - W - i)
            q[max(0, k - 5):k + 6] = 0
    cand = np.unique(cand)
    end = max(int(st[-1]), 1)
    ks = np.unique(np.concatenate([[0], np.linspace(-3e-4, 3e-4, min(601, 2 * int(3e-4 * end) + 1))]))
    best = (-1, 0, 0.)
    for o in cand:                                      # o fits one of the pieces: which clock makes it fit them all?
        for piv in (0, end):
            at = np.rint(o + (st[:, None] - piv) * ks[None] + st[:, None]).astype(int) + W
            v = sum(np.where((p >= 0) & (p < len(x_)), x_[np.clip(p, 0, len(x_) - 1)], 0) for x_, p in zip(R, at))
            k = int(v.argmax())
            if v[k] > best[0]:
                best = (float(v[k]), o - piv * ks[k], float(ks[k]))
    return t0 + best[1] / 100., best[2], len(x) / 8000., best[0] / len(st)


def onsets(x, hop=44, win=512):
    """when things start, in 24 frequency bands, every ms: the same through EQ, a limiter or a stretcher, unlike the samples"""
    n, w = (len(x) - win) // hop, np.hanning(win)
    e = np.unique(np.geomspace(2, win // 2, 25).astype(int))
    f = np.abs(np.fft.rfft(np.lib.stride_tricks.sliding_window_view(x, win)[::hop][:n] * w, axis=1))
    b = np.log1p(30 * np.stack([f[:, i:j].mean(1) for i, j in zip(e, e[1:])], 1))
    k = np.hanning(9)[1:-1]
    b = np.apply_along_axis(lambda q: np.convolve(q, k / k.sum(), "same"), 0, b)
    d = np.maximum(np.diff(b, axis=0), 0)
    return (d - d.mean(0)) / (d.std(0) + 1e-9)


def lag_of(seg, ref, m=60):
    """ref has m ms more on both sides -> likeness for every lag -m..+m ms"""
    a, b = onsets(seg), onsets(ref)
    n = min(len(a), len(b) - 2 * m)
    return np.array([(a[:n] * b[k:k + n]).mean() for k in range(2 * m + 1)])


def fine_mix(mix, decks, t0, at, k0, tmp):
    """the recording against the decks at many places: (where it starts to the ms, how much faster its clock runs, places used)"""
    f = os.path.join(tmp, "mix.s16")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mix, "-f", "s16le", "-ac", "1", "-ar", str(FS), f], capture_output=True)
    x = np.memmap(f, np.int16, "r")
    N, M, L = FS * 3, 60 * 44, min(len(d) for d in decks)
    a, b = max(0, int((at - t0) * FS)) + M, min(L, int((at - t0) * FS + len(x) * (1 + k0))) - N - M
    pts = []
    for i in np.linspace(a, b, 60).astype(int) if b > a else ():
        j = int(round((i / FS - at + t0) / (1 + k0) * FS))
        ref = sum(np.asarray(d[i - M:i + N + M]).mean(1) for d in decks)
        if j < 0 or j + N > len(x) or np.abs(ref).max() < .02:
            continue
        r = lag_of(x[j:j + N].astype(np.float32) / 32768, ref)
        k = int(r.argmax())
        rest = np.delete(r, range(max(0, k - 15), k + 16))
        if 3 < k < 117 and r[k] > .12 and r[k] > 1.8 * rest.max():      # a clear one only
            p, q, s = r[k - 1:k + 2]
            pts.append((j / FS, k - 60 + .5 * (p - s) / (p - 2 * q + s) + 1000 * (i / FS + t0 - at - j / FS)))
    del x
    if len(pts) < 5:
        return at, k0, len(pts)
    t, y = np.array(pts).T
    k = 1000 * k0
    if t[-1] - t[0] > 120:                                  # two clocks: they drift apart by some ms an hour or more
        i, j = np.triu_indices(len(t), 1)
        far = t[j] - t[i] > (t[-1] - t[0]) / 4
        k = float(np.median((y[j] - y[i])[far] / (t[j] - t[i])[far]))
    return at + float(np.median(y - k * t)) / 1000., k / 1000., len(pts)


def make(raw, stick, out, which=-1, mix=None, log=print, prog=lambda f, n="": None, wavs=True):
    import tempfile
    all_ = sets(raw)
    if not all_:
        raise SetError("there is no set in this file")
    cs, me = clips(all_[which])
    if not cs:
        raise SetError("nothing was played in this set")
    prog(.02, "Finding the tracks")
    miss = resolve(cs, library(stick))
    for m in miss:
        log(f"NOT FOUND on this stick, left out: {m}")
    cs = [c for c in cs if c.track["lib"]]
    cs = sorted((k for c in cs for k in (from_beats(c) if hasattr(c, "beats") else [c])), key=lambda c: c.start)
    if not cs:
        raise SetError("none of the played tracks is on this stick")
    os.makedirs(os.path.join(out, "Tracks"), exist_ok=True)
    seen = {}
    for c in cs:
        f = c.track["lib"]["file"]
        if f not in seen:
            seen[f] = os.path.join("Tracks", os.path.basename(f))
            shutil.copyfile(f, os.path.join(out, seen[f]))
        c.track["rel"] = seen[f].replace(os.sep, "/")
    name = os.path.basename(os.path.normpath(out))
    bpm = main_tempo(cs)
    T0 = origin(cs, bpm)
    T1 = max(c.end for c in cs)
    pl, decks, mx = players_of(cs, me), [], None
    if wavs or mix:
        with tempfile.TemporaryDirectory() as tmp:
            for i, (p, n) in enumerate(pl):
                y = render([c for c in cs if c.player == p], T0, T1, tmp, lambda f: prog(.05 + .85 * (i + f) / len(pl), f"Making {n}.wav"))
                decks.append(y)
                y = None
            pk = max(peak(y) for y in decks)            # one and the same for all decks: their balance stays
            for y, (p, n) in zip(decks, pl):
                if wavs:
                    wav(os.path.join(out, n + ".wav"), y, 1 / max(pk, 1.))
                    log(f"{n}.wav  {len(y) / FS / 60:.1f} min")
            if pk > 1:
                log(f"(all turned down {20 * np.log10(pk):.1f} dB: they would clip)")
            if mix:
                prog(.92, "Lining up the recording")
                at, drift, dur, sure = find_mix(mix, decks, T0)
                if sure >= 5:
                    at, drift, places = fine_mix(mix, decks, T0, at, drift, tmp)
            decks.clear()
            y = None                                    # (Windows: the file must be let go of before the folder goes)
    if mix:
        if sure < 5:
            log("The recording does not seem to be of this set: left out")
        else:
            rel = "Recording" + os.path.splitext(mix)[1]
            shutil.copyfile(mix, os.path.join(out, rel))
            mx = (rel, at, dur, 1 + drift)                  # so many s of ours for one of its
            log(f"Recording ({sure:.0f}) starts {at - T0:+.3f} s from the project's start" + (f", its clock was {drift * 1e6:+.0f} ppm off (put right)" if drift else "") + ("" if places >= 5 else " (to some 10 ms: no clear places)"))
    rpp(cs, pl, bpm, T0, os.path.join(out, name + ".rpp"), mx)
    log(f"{name}.rpp  (Reaper) {bpm:g} BPM, {len(cs)} clips")
    tpl = live_template()
    if tpl:
        als(cs, pl, bpm, T0, os.path.join(out, name + ".als"), tpl, mx)
        log(f"{name}.als  (Ableton Live)")
    else:
        log("No Ableton Live on this computer: no .als (Reaper's project and the deck files are there)")
    lines, last = [], {}
    for c in cs:
        if last.get(c.player) != c.track["lib"]["id"]:
            last[c.player] = c.track["lib"]["id"]
            s = int(c.start - T0)
            lines.append(f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}  Deck {c.player or me or 1}  {label(c)}")
    open(os.path.join(out, "tracklist.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    prog(1, "Done")
    return cs, pl, bpm, T0


def main():
    a = sys.argv[1:]
    if len(a) < 2 or a[0] not in ("list", "make"):
        sys.exit(__doc__)
    raw = open(a[1], "rb").read()
    try:
        if a[0] == "list":
            for i, ev in enumerate(sets(raw), 1):
                cs, me = clips(ev)
                d = max((c.end for c in cs), default=0) - min((c.start for c in cs), default=0)
                print(f"{i}: {d / 60:.0f} min, {len({(c.player, c.track['id']) for c in cs})} tracks, {len(cs)} clips")
            return
        opt = lambda k: a[a.index(k) + 1] if k in a else None        # noqa: E731
        make(raw, a[2], a[3], int(opt("--set") or 0) - 1, opt("--mix"))
        print("RESULT: PASS")
    except SetError as e:
        sys.exit(f"FAIL: {e}")


if __name__ == "__main__":
    main()
