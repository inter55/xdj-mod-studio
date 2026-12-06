#!/usr/bin/env python3
"""stems4.py -- STEMS-4 files for live stem mute/solo on the XDJ-700.

One ordinary 16-bit stereo WAV/AIFF: the normal MIX (plays and analyses as
a plain track everywhere) + one extra chunk holding 4 sample-aligned
stereo stem planes in the same sample format as the mix, + a fixed 128-B
trailer at the very end of the file:

  +0  "XST4"   +4 data_off (mix sample data, file offset)
  +8  data_len (bytes)   +12 u8 big_endian (AIFF=1)  +13 u8 nplanes (4)
  +16 rel[4]   u32: plane k sample data = file offset data_off + rel[k]
  +32 order    "VDBO" (vocals, drums, bass, other = PERFORM STEMS pads)
  +36 u8 flags  bit0 = the mix is EXACTLY the sum of the planes (2026-11-24:
                stems lined up + scaled to the mix, the separation's leftover
                folded into OTHER), so the deck may mute as mix - stem
  ...zero to 128
WAV chunk `xst4`, AIFF `APPL` + "XST4". On the deck, tools/stems/sm.c
hooks the audio file reads: with any stem muted it reads the 4 planes at
the play position and sums the ones that are ON (clipped), so muting is
sample-accurate and needs no audio-chip work.

  stems4.py build MIX OUT --vocals V --drums D --bass B --other O
  stems4.py selftest
"""
import argparse
import os
import struct
import subprocess
import sys
import tempfile

import numpy as np

sys.path[:0] = [".", "tools"]
from stemfile import decode, probe_rate, fit           # noqa: E402
from versionfile import mix_data_span, write_mix        # noqa: E402

MAGIC = b"XST4"
EXACT = 1      # trailer +36 bit0: mix == sum of the planes (deck may subtract)
TRAILER = 128
ORDER = ("vocals", "drums", "bass", "other")          # pad / bit order


def even_chunks(path, aiff):
    """Rewrite so every top-level chunk has an even length.

    RIFF/AIFF put a pad byte AFTER an odd chunk. That is legal, but the
    deck's parser loses its place on it when it opens the file from the
    rekordbox library: ffmpeg's 115-byte ID3 chunk made a replaced track
    hang at loading even on stock firmware (emulator, 2026-11-02).
    rekordbox's own files only have even chunks.

    The zero byte goes INSIDE the chunk (and, for ID3, its own synchsafe
    size is bumped too) so the chunk size, the tag size and the next chunk
    header all agree -- there is no stray byte for a parser to trip on."""
    b = open(path, "rb").read()
    fmt = ">I" if aiff else "<I"
    out, i = bytearray(b[:12]), 12
    while i + 8 <= len(b):
        cid = b[i:i + 4]
        n = struct.unpack_from(fmt, b, i + 4)[0]
        data = bytearray(b[i + 8:i + 8 + n])
        if len(data) < n:                      # truncated: keep what is there
            n = len(data)
        if n & 1:
            data += b"\0"
            n += 1
            if bytes(data[:3]) == b"ID3" and len(data) >= 10:
                sz = ((data[6] & 0x7f) << 21) | ((data[7] & 0x7f) << 14) \
                     | ((data[8] & 0x7f) << 7) | (data[9] & 0x7f)
                sz += 1
                for k in range(4):
                    data[6 + k] = (sz >> (7 * (3 - k))) & 0x7f
        out += cid + struct.pack(fmt, n) + bytes(data)
        i += 8 + n
    if i < len(b):                             # stray pad byte / junk tail
        out += b[i:]
    struct.pack_into(fmt, out, 4, len(out) - 8)
    open(path, "wb").write(bytes(out))


def chunks(path):
    """Every top-level chunk as (id, size, offset); asserts they are all
    even, none overruns and nothing is left dangling at the end."""
    b = open(path, "rb").read()
    big = b[:4] == b"FORM"
    fmt = ">I" if big else "<I"
    out, i = [], 12
    while i + 8 <= len(b):
        cid = b[i:i + 4]
        n = struct.unpack_from(fmt, b, i + 4)[0]
        assert n % 2 == 0, f"odd chunk {cid!r} of {n} bytes at {i} in {path}"
        assert i + 8 + n <= len(b), f"chunk {cid!r} overruns {path}"
        out.append((cid, n, i))
        i += 8 + n
    assert i == len(b), f"{len(b) - i} stray bytes after the last chunk in {path}"
    return out


MAXLAG = 4800          # 0.1 s: an MP3 decoder delay is ~1105 samples


def plane_lag(mix, planes, secs=30):
    """2026-11-24 (deck: drums 'doubled', 25 ms late): Demucs can decode an
    MP3 WITHOUT skipping the encoder delay, so every stem came out 1105
    samples behind the mix. Returns d such that stem[t + d] lines up with
    mix[t] (positive = stems late), from a cross-correlation of the mono sum
    over up to `secs` from the middle of the track."""
    n = min(len(mix), min(len(p) for p in planes))
    if n < 8 * MAXLAG:
        return 0
    w = min(n - 2 * MAXLAG, secs * 44100)
    a = (n - w) // 2
    m = mix[a:a + w].astype(np.float64).sum(axis=1)
    t = sum(p[a:a + w].astype(np.float64).sum(axis=1) for p in planes)
    N = 1 << (2 * w - 1).bit_length()
    c = np.fft.irfft(np.fft.rfft(t, N) * np.conj(np.fft.rfft(m, N)), N)
    c = np.concatenate([c[-MAXLAG:], c[:MAXLAG + 1]])
    k = int(np.argmax(c))
    # only move when the best lag clearly beats "as written" (periodic test
    # tones tie at every period; a real offset wins by a wide margin)
    if c[k] <= 1.05 * max(c[MAXLAG], 0.0) or c[k] <= 0:
        return 0
    return k - MAXLAG


def _stft(x, n, hop):
    """numpy STFT (periodic Hann, zero-padded by n at both ends). 1.3.1: the
    packaged apps ship numpy but NOT scipy, so scipy.signal made every stems
    job (and Repair) fail there -- Reddit 2026-12-03."""
    w = np.hanning(n + 1)[:-1]
    x = np.concatenate([np.zeros(n), np.asarray(x, np.float64), np.zeros(n)])
    nf = 1 + max(0, (len(x) - n + hop - 1) // hop)
    x = np.pad(x, (0, (nf - 1) * hop + n - len(x)))
    idx = np.arange(n)[None, :] + hop * np.arange(nf)[:, None]
    return np.fft.rfft(x[idx] * w, axis=1)


def _istft(F, n, hop, length):
    """inverse of _stft (weighted overlap-add): _istft(_stft(x)) == x"""
    w = np.hanning(n + 1)[:-1]
    fr = np.fft.irfft(F, n, axis=1) * w
    nf = fr.shape[0]
    out = np.zeros((nf - 1) * hop + n)
    ws = np.zeros_like(out)
    for i in range(nf):
        out[i * hop:i * hop + n] += fr[i]
        ws[i * hop:i * hop + n] += w * w
    out = np.where(ws > 1e-8, out / np.maximum(ws, 1e-8), 0.0)
    return out[n:n + length]


def split_residual(res, planes, seg=44100 * 20, ctx=8192, nper=2048, pw=1.0):
    """Share what the separation missed (res = mix - sum of scaled stems)
    between the four stems by who owns each time/frequency cell (Wiener-style
    masks |S_k|^2 / sum |S_j|^2), so the drum part of it goes to DRUMS.
    2026-11-24 deck: folding ALL of it into OTHER left a drum ghost when
    DRUMS was muted. Float arrays (frames, ch) in, list of 4 float arrays out;
    they sum to res (to float rounding)."""
    n = len(res)
    out = [np.zeros_like(res) for _ in planes]
    hop = nper // 4
    for a in range(0, n, seg):
        b = min(n, a + seg)
        lo, hi = max(0, a - ctx), min(n, b + ctx)
        for ch in range(res.shape[1]):
            P = [_stft(p[lo:hi, ch], nper, hop) for p in planes]
            E = [np.abs(x) ** (2 * pw) for x in P]
            tot = sum(E) + 1e-9
            R = _stft(res[lo:hi, ch], nper, hop)
            for k in range(len(planes)):
                y = _istft(R * (E[k] / tot), nper, hop, hi - lo)
                out[k][a:b, ch] = y[a - lo:b - lo]
    return out


def fold(mix, planes, share=True):
    """2026-11-24: make the mix EXACTLY the sum of the four planes, so the deck
    can mute a stem as (mix - stem). Scales the stems to the master's level
    (one least-squares gain; a mastered mix is louder than the separated
    stems, Get Lucky 1.20x), shares what the separation missed between the
    stems (split_residual), and makes OTHER take the rounding (other = mix -
    vocals - drums - bass). -> (planes int32, gain, clipped)"""
    m = mix.astype(np.int64)
    t = sum(p.astype(np.int64) for p in planes)
    tt = float((t.astype(np.float64) ** 2).sum())
    g = float((m.astype(np.float64) * t).sum()) / tt if tt else 1.0
    g = min(max(g, 0.5), 2.0)
    f = [p.astype(np.float64) * g for p in planes]
    if share:
        res = m.astype(np.float64) - sum(f)
        f = [a + r for a, r in zip(f, split_residual(res, f))]
    out = [np.clip(np.rint(p), -32768, 32767).astype(np.int64) for p in f[:3]]
    o = m - out[0] - out[1] - out[2]        # takes the clipped peaks too
    # Where OTHER would pass the 16-bit rails (a few loud peaks: Get Lucky 138
    # samples, up to 6691 over), hand the overflow to the stems that still
    # have room. The sum stays EXACTLY the mix: four in-range planes can
    # always hold any in-range mix sample.
    over = o - np.clip(o, -32768, 32767)
    o -= over
    for k in range(3):
        if not over.any():
            break
        room = np.where(over > 0, 32767 - out[k], -32768 - out[k])
        take = np.where(over > 0, np.minimum(over, room), np.maximum(over, room))
        out[k] += take
        over -= take
    clipped = int(np.count_nonzero(over))   # only these break "exact" (never
    out.append(o)                           # for an in-range mix)
    out = [np.clip(o, -32768, 32767).astype(np.int32) for o in out]
    return out, g, clipped


def shift(a, d):
    """drop d leading frames (d > 0) or prepend -d frames of silence"""
    if d > 0:
        return a[d:]
    if d < 0:
        return np.vstack([np.zeros((-d, a.shape[1]), a.dtype), a])
    return a


def build(mix_src, out, stems, aiff=None, progress=None):
    """stems = {"vocals": path, "drums": path, "bass": path, "other": path}"""
    aiff = out.lower().endswith((".aif", ".aiff")) if aiff is None else aiff
    rate = probe_rate(mix_src)
    if rate not in (44100, 48000):
        conv = os.path.join(tempfile.mkdtemp(), "src48.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mix_src, "-ar", "48000",
                        "-ac", "2", "-c:a", "pcm_s16le", conv], check=True)
        mix_src, rate = conv, 48000
    if progress:
        progress(0.05, "writing the mix")
    write_mix(mix_src, out, rate, aiff)
    even_chunks(out, aiff)
    d_off, d_len, big = mix_data_span(out)
    frames = d_len // 4
    raw = []
    for i, k in enumerate(ORDER):
        if progress:
            progress(0.1 + 0.6 * i / 4, f"adding the {k} stem")
        raw.append(decode(stems[k], rate, 2).astype(np.int32))
    mixa = np.frombuffer(open(out, "rb").read()[d_off:d_off + d_len],
                         ">i2" if big else "<i2").reshape(-1, 2)
    lag = plane_lag(mixa, raw)
    if lag and progress:
        progress(0.72, f"stems were {lag} samples off the mix -- lined up")
    al = [fit(shift(a, lag), frames) for a in raw]
    al, gain, clipped = fold(mixa[:frames], al)
    if progress:
        progress(0.75, f"stems scaled x{gain:.3f}, the rest folded into OTHER"
                 + (f" ({clipped} samples clipped)" if clipped else ""))
    planes = []
    for a in al:
        planes.append(np.asarray(a, dtype=">i2" if big else "<i2").tobytes())
        assert len(planes[-1]) == d_len
    b = bytearray(open(out, "rb").read())
    head = len(b) + (12 if aiff else 8)                 # chunk header (+OSType)
    pad = (-head) % 4
    pad += pad & 1                                     # body must END even too
    first = head + pad
    rel = [first + k * d_len - d_off for k in range(4)]
    body = bytes(pad) + b"".join(planes)
    if aiff:
        b += b"APPL" + struct.pack(">I", 4 + len(body)) + b"XST4" + body
    else:
        b += b"xst4" + struct.pack("<I", len(body)) + body
    if len(body) & 1:
        b += b"\0"
    tb = struct.pack("<4sIIBB2x4I4sB", MAGIC, d_off, d_len, int(big), 4, *rel, b"VDBO",
                     EXACT)
    tb = tb.ljust(TRAILER, b"\0")
    if aiff:
        b += b"APPL" + struct.pack(">I", 4 + TRAILER) + b"XS4Z" + tb
        struct.pack_into(">I", b, 4, len(b) - 8)
    else:
        b += b"xs4t" + struct.pack("<I", TRAILER) + tb
        struct.pack_into("<I", b, 4, len(b) - 8)
    assert bytes(b[-TRAILER:-TRAILER + 4]) == MAGIC
    open(out, "wb").write(b)
    if progress:
        progress(1.0, "stems file written")
    return out


def read(path):
    """-> (d_off, d_len, big, {name: int16 stereo array}, mix array)"""
    b = open(path, "rb").read()
    t = b[-TRAILER:]
    assert t[:4] == MAGIC, "not a STEMS-4 file"
    d_off, d_len, big, n = struct.unpack_from("<IIBB", t, 4)
    rel = struct.unpack_from("<4I", t, 16)
    dt = ">i2" if big else "<i2"
    mix = np.frombuffer(b[d_off:d_off + d_len], dt)
    st = {k: np.frombuffer(b[d_off + rel[i]:d_off + rel[i] + d_len], dt)
          for i, k in enumerate(ORDER)}
    return d_off, d_len, big, st, mix


def expected(st, mask, dt="<i2"):
    """what the deck should play with mute mask (bit i = ORDER[i] muted)"""
    acc = np.zeros(len(next(iter(st.values()))), np.int64)
    for i, k in enumerate(ORDER):
        if not mask & (1 << i):
            acc += st[k].astype(np.int64)
    return np.clip(acc, -32768, 32767).astype(dt)


def odd_chunk_case():
    """even_chunks must turn an odd chunk into an even one AND still find the
    next chunk (ffmpeg's 115-B AIFF ID3 chunk is the real-world case)."""
    td = tempfile.mkdtemp()
    p = os.path.join(td, "odd.wav")
    fmt = struct.pack("<HHIIHH", 1, 2, 44100, 44100 * 4, 4, 16)
    odd = b"a" * 7                     # odd body + the pad byte RIFF adds
    data = b"\0\0" * 100
    payload = b"WAVE"
    for cid, c in ((b"fmt ", fmt), (b"junk", odd), (b"data", data)):
        payload += cid + struct.pack("<I", len(c)) + c + (b"\0" if len(c) & 1 else b"")
    open(p, "wb").write(b"RIFF" + struct.pack("<I", len(payload)) + payload)
    even_chunks(p, False)
    cs = {c[0]: c[1] for c in chunks(p)}
    good = cs.get(b"junk") == 8 and set(cs) == {b"fmt ", b"junk", b"data"}
    print(f"odd chunk: source 7 B -> {cs.get(b'junk')} B, "
          f"chunks {sorted(k.decode(errors='replace') for k in cs)} "
          f"-> {'ok' if good else 'FAIL'}")
    return good


def lag_case():
    """stems decoded 1105 samples late (MP3 encoder delay) are lined up"""
    rng = np.random.default_rng(7)
    sr, n, d = 44100, 44100 * 6, 1105
    st = [rng.integers(-3000, 3000, (n, 2)).astype(np.int32) for _ in range(4)]
    mix = sum(st)
    late = [np.vstack([np.zeros((d, 2), np.int32), p]) for p in st]
    got = plane_lag(mix, late)
    back = [fit(shift(p, got), n) for p in late]
    ok = got == d and all(np.array_equal(a, b) for a, b in zip(back, st))
    early = [p[d:] for p in st]
    ok &= plane_lag(mix, early) == -d
    print(f"lag: stems {d} late -> found {got}, lined up {ok}")
    return ok


def selftest():
    td = tempfile.mkdtemp()
    sr = 44100
    t = np.arange(sr * 3) / sr
    paths = {}
    for i, k in enumerate(ORDER):
        x = (0.2 * np.sin(2 * np.pi * (220 * (i + 1)) * t) * 32767).astype(np.int16)
        p = os.path.join(td, k + ".wav")
        import wave
        with wave.open(p, "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes(np.repeat(x, 2).tobytes())
        paths[k] = p
    mixp = os.path.join(td, "mix.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + sum((["-i", paths[k]] for k in ORDER), [])
                   + ["-filter_complex", "amix=inputs=4:normalize=0", "-c:a", "pcm_s16le", mixp],
                   check=True)
    ok = True
    for ext in ("wav", "aiff"):
        out = os.path.join(td, f"S.{ext}")
        build(mixp, out, paths)
        d_off, d_len, big, st, mix = read(out)
        dt = ">i2" if big else "<i2"
        tot = sum(st[k].astype(np.int32) for k in ORDER)
        ok &= np.array_equal(tot, mix.astype(np.int32))
        ok &= bool(open(out, "rb").read()[-TRAILER + 36] & EXACT)
        for k in ORDER[:3]:
            ref = fit(decode(paths[k], sr, 2).astype(np.int32), d_len // 4)
            ok &= np.abs(st[k].astype(np.int32) - ref.ravel()).max() <= 2
        # the mix still decodes as a normal track of the right length
        dec = decode(out, sr, 2)
        ok &= abs(dec.size - d_len // 2) <= 4
        cs = chunks(out)            # every chunk even, nothing stray at the end
        print(f"{ext}: mix == sum of planes, flagged exact, plays as a normal {dec.size / 2 / sr:.2f} s "
              f"track; chunks {[(c[0].decode(errors='replace'), c[1]) for c in cs]}")
    ok &= odd_chunk_case()
    ok &= lag_case()
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def realign(path, dry=False):
    """Repair an existing STEMS-4 file in place (same size): line the planes up
    with the mix, scale + fold so mix == sum of planes, set the EXACT flag.
    -> (lag, gain, clipped, flagged_before)"""
    d_off, d_len, big, st, mix = read(path)
    dt = ">i2" if big else "<i2"
    b = open(path, "rb").read()
    tr = b[-TRAILER:]
    was = bool(tr[36] & 1)
    P = [st[k].reshape(-1, 2).astype(np.int32) for k in ORDER]
    m = mix.reshape(-1, 2)
    lag = plane_lag(m, P)
    if dry or was:
        return lag, 1.0, 0, was
    frames = d_len // 4
    al, g, clipped = fold(m, [fit(shift(p, lag), frames) for p in P])
    rel = struct.unpack_from("<4I", tr, 16)
    with open(path, "r+b") as f:
        for k, r in enumerate(rel):
            f.seek(d_off + r)
            f.write(np.asarray(al[k], dtype=dt).tobytes())
        f.seek(len(b) - TRAILER + 36)
        f.write(bytes([tr[36] | EXACT]))
    return lag, g, clipped, was


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "selftest", "realign", "check"])
    ap.add_argument("mix", nargs="?")
    ap.add_argument("out", nargs="?")
    for k in ORDER:
        ap.add_argument(f"--{k}")
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    if a.cmd in ("realign", "check"):
        lag, g, clipped, was = realign(a.mix, dry=a.cmd == "check")
        if was:
            print(f"{a.mix}: already exact (mix == sum of stems)")
        elif a.cmd == "check":
            print(f"{a.mix}: NOT exact; stems {lag} samples off the mix")
        else:
            print(f"{a.mix}: stems {lag} samples off -> lined up, scaled x{g:.3f}, "
                  f"leftover shared between the stems, {clipped} samples clipped; now exact")
        return 0
    build(a.mix, a.out, {k: getattr(a, k) for k in ORDER})
    print("written", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
