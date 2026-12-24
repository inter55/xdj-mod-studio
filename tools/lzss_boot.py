"""XDJ-700 LZSS — transcribed from the boot stub at MAIN.img 0x0900-0x09C2.

Ground truth, not inference. See CODEC.md.
  ring   4096 B at 0x0FFFD340, PRE-FILLED 0x20 for the first N-F=4078 bytes
  r0     4078
  flags  LSB first, 8 per byte, bit SET = literal
  match  i = b1 | ((b2 & 0xF0) << 4)      absolute ring index
         L = (b2 & 0x0F) + 3              3..18
  stream starts at block_base+4 and is `len` bytes long (the leading
  01 00 EE FF is STREAM DATA, not a magic header)
"""
N, F, THR = 4096, 18, 2
R0 = N - F

def decode(src):
    rb = bytearray([0x20]) * R0 + bytearray(N - R0)
    r, out, p, n = R0, bytearray(), 0, len(src)
    while p < n:
        fl = src[p]; p += 1
        for _ in range(8):
            if p >= n: return bytes(out)
            if fl & 1:
                c = src[p]; p += 1
                out.append(c); rb[r] = c; r = (r + 1) & (N - 1)
            else:
                if p + 1 >= n: return bytes(out)
                b1, b2 = src[p], src[p + 1]; p += 2
                i = b1 | ((b2 & 0xF0) << 4)
                for k in range((b2 & 0x0F) + THR + 1):
                    c = rb[(i + k) & (N - 1)]
                    out.append(c); rb[r] = c; r = (r + 1) & (N - 1)
            fl >>= 1
    return bytes(out)

def longest(V, base):
    """longest match (length, distance) at every position from `base` on, numpy.
    Positions with the same first 3 bytes are chained; all of a slice walk
    their chains together and drop out at 18 bytes or past the window."""
    import numpy as np
    n = len(V)
    a = np.frombuffer(V + bytes(32), np.uint8)
    g = a[:n].astype(np.uint32) | a[1:n + 1].astype(np.uint32) << 8 | a[2:n + 2].astype(np.uint32) << 16
    o = np.argsort(g, kind="stable").astype(np.int32)
    prev = np.full(n, -1, np.int32)
    same = g[o[1:]] == g[o[:-1]]
    prev[o[1:][same]] = o[:-1][same]
    del g, o, same
    w = sum(a[k:n + k].astype(np.uint64) << np.uint64(8 * k) for k in range(8))     # 8 bytes at once
    w = np.concatenate([w, np.zeros(32, np.uint64)])
    ln, ds = np.zeros(n, np.uint8), np.zeros(n, np.uint16)

    def low(x):                                         # equal low bytes of an XOR, 0..8
        r = np.full(len(x), 8, np.uint8)
        nz = x != 0
        y = x[nz]
        y = y & (~y + np.uint64(1))
        r[nz] = (np.log2(y.astype(np.float64)) / 8).astype(np.uint8)
        return r
    for s0 in range(base, n, 1 << 20):
        p = np.arange(s0, min(s0 + (1 << 20), n - 2), dtype=np.int32)
        c = prev[p]
        for _ in range(N):
            k = (c >= 0) & (p - c < N)
            p, c = p[k], c[k]
            if not len(p):
                break
            m = low(w[p] ^ w[c])
            f = m == 8
            if f.any():
                m2 = low(w[p[f] + 8] ^ w[c[f] + 8])
                h = m2 == 8
                m2[h] += np.minimum(low(w[p[f][h] + 16] ^ w[c[f][h] + 16]), 2)
                m[f] += m2
            m = np.minimum(np.minimum(m, F), n - p).astype(np.uint8)
            b = m > ln[p]
            ln[p[b]] = m[b]
            ds[p[b]] = (p - c)[b]
            k = m < F
            p, c = p[k], prev[c[k]]
    ln[ln < 3] = 0
    return ln, ds


def encode(data, best=True):
    """decode(encode(x)) == x. 2026-12-23: the shortest stream there is (every
    position's longest match, then the cheapest way through: a literal costs 9
    bits, a match 17) -- tens of KB smaller than looking one byte ahead, which
    is what the flash slot is short of. Without numpy: encode_lazy."""
    if best:
        try:
            import numpy as np
        except ImportError:
            best = False
    if not best:
        return encode_lazy(data)
    PRE = bytes(N - R0) + b'\x20' * R0
    V, base = PRE + data, N
    try:
        ln, ds = longest(V, base)               # ~1.2 GB for a moment
    except MemoryError:
        return encode_lazy(data)
    n = len(data)
    L_ = ln[base:].tolist()
    cost, take = [0] * (n + 1), bytearray(n)
    nxt = 0
    for p in range(n - 1, -1, -1):
        nxt += 9
        m = L_[p]
        if m:
            t = cost[p + m] + 17
            if t < nxt:
                nxt = t
                take[p] = m
        cost[p] = nxt
    del cost, L_
    D = ds[base:]
    out, chunk, flags, nf, p = bytearray(), bytearray(), 0, 0, 0
    while p < n:
        m = take[p]
        if m:
            i = (R0 + p - int(D[p])) & (N - 1)
            chunk += bytes((i & 0xFF, ((i >> 4) & 0xF0) | (m - THR - 1)))
            p += m
        else:
            flags |= 1 << nf
            chunk.append(data[p])
            p += 1
        nf += 1
        if nf == 8:
            out.append(flags)
            out += chunk
            flags = nf = 0
            chunk = bytearray()
    if nf:
        out.append(flags)
        out += chunk
    return bytes(out)


def encode_lazy(data, lazy=True):
    """Okumura-compatible encoder. decode(encode(x)) == x, byte-exact.

    Greedy alone loses to Pioneer's compressor on some inputs. Lazy matching
    (emit a literal when position p+1 has a strictly longer match) recovers
    several KB on an 18 MB payload, which is the difference between fitting the
    flash slot and not.
    """
    PRE = bytes(N - R0) + b'\x20' * R0          # ring seen as history
    V = PRE + data
    nV, base = len(V), len(PRE)
    head = {}
    for j in range(base - 2):
        head.setdefault(V[j:j+3], []).append(j)

    def best_at(p):
        """-> (length, distance) of the longest match at p, or (0, 0)."""
        if p + 2 >= nV:
            return 0, 0
        bl, bd = 0, 0
        for j in head.get(V[p:p+3], ())[-1:-4097:-1]:
            d = p - j
            if d > N:
                break
            l = 3
            while l < F and p + l < nV and V[j + l] == V[p + l]:
                l += 1
            if l > bl:
                bl, bd = l, d
                if l == F:
                    break
        return bl, bd

    out = bytearray(); flags = 0; nf = 0; chunk = bytearray()
    p = base
    pend = None                                   # carried match from lookahead
    while p < nV:
        if pend is not None:
            bl, bd = pend; pend = None
        else:
            bl, bd = best_at(p)
        if lazy and bl >= 3 and bl < F:
            nl, nd = best_at(p + 1)
            if nl > bl:                           # better to start one later
                bl, bd, pend = 0, 0, (nl, nd)
        if bl >= 3:
            r = (R0 + p - base) & (N - 1)
            i = (r - bd) & (N - 1)
            chunk += bytes((i & 0xFF, ((i >> 4) & 0xF0) | (bl - THR - 1)))
            step = bl
        else:
            flags |= 1 << nf
            chunk.append(V[p]); step = 1
        nf += 1
        if nf == 8:
            out.append(flags); out += chunk
            flags = 0; nf = 0; chunk = bytearray()
        for k in range(p, min(p + step, nV - 2)):
            c = head.setdefault(V[k:k+3], [])
            c.append(k)
            if len(c) > 8192:
                del c[:4096]
        p += step
    if nf:
        out.append(flags); out += chunk
    return bytes(out)
