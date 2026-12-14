"""lz.py -- packer for the screens (ve.c lz_unpack): byte c < 128 = c+1 plain
bytes follow; c >= 128 = copy (c & 127) + 4 bytes from u16 LE back."""


def pack(b):
    out, n, i, lit = bytearray(), len(b), 0, 0
    tab = {}

    def flush(a, z):
        while a < z:
            k = min(128, z - a)
            out.append(k - 1)
            out.extend(b[a:a + k])
            a += k
    while i < n:
        best, off = 0, 0
        key = b[i:i + 4]
        if len(key) == 4:
            for j in reversed(tab.get(key, ())):
                if i - j > 65535:
                    break
                m = 4
                while m < 131 and i + m < n and b[j + m] == b[i + m]:
                    m += 1
                if m > best:
                    best, off = m, i - j
                    if m == 131:
                        break
        step = best if best >= 4 else 1
        if best >= 4:
            flush(lit, i)
            out.extend((128 | best - 4, off & 255, off >> 8))
            lit = i + best
        for k in range(i, min(i + step, n - 3)):
            q = tab.setdefault(b[k:k + 4], [])
            q.append(k)
            if len(q) > 24:
                del q[0]
        i += step
    flush(lit, n)
    return bytes(out)


def unpack(b):
    o, i = bytearray(), 0
    while i < len(b):
        c = b[i]; i += 1
        if c < 128:
            o += b[i:i + c + 1]; i += c + 1
        else:
            d = b[i] | b[i + 1] << 8; i += 2
            for _ in range((c & 127) + 4):
                o.append(o[-d])
    return bytes(o)
