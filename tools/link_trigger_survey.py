#!/usr/bin/env python3
"""link_trigger_survey.py [PACK.BIN] -- static evidence for the LINK stick
loader trigger (docs/LINK_STICK_LOADER.md). Read-only; needs the decoded
image (/tmp/dec4.bin, else cache/blk1.bin).

Prints, for every candidate pool word: its value, every PC-relative mov.l
user in the image, and every data word pointing at it (P1/P2/P3 aliases,
CLAUDE.md "uncached-alias xrefs"); the Tot_MainTASK task record; and, if a
pack is given, whether any pack run touches a candidate.
"""
import array
import os
import struct
import sys

IMG = "/tmp/dec4.bin" if os.path.exists("/tmp/dec4.bin") else "cache/blk1.bin"
d = open(IMG, "rb").read()
B = 0x08000000
W = array.array("I", d[:len(d) // 4 * 4])

# pool word -> what it is (all inside Tot_MainTASK's handler FUN_08D799FA)
CANDIDATES = {
    0x08D7A24C: "0x138c 'remote device analysed' -> mount-table state setter "
                "0x08CF4876(pl, dev, 2)  [RECOMMENDED]",
    0x08D7A270: "0x138c -> UI-state getter 0x08CF37D6() (no args)",
    0x08D7A4F0: "0x138c -> set_flg 0x08E009AC(flg, player/device bit)",
    0x08D79BAC: "0x65 'NFS mount' -> mount-table writer 0x08CF456E(pl, dev, letter, pcletter)",
    0x08DDF7F4: "generic fopen -> NFS open (linkrgb's hook, in the pack)",
    0x08DE39A4: "MYSETTING.DAT reader open (today's loader hook)",
}


def r32(a):
    return struct.unpack_from("<I", d, a - B)[0]


def users(p):
    out = []
    for x in range(max(B, p - 1024) & ~1, p, 2):
        h = struct.unpack_from("<H", d, x - B)[0]
        if h >> 12 == 0xD and ((x + 4) & ~3) + (h & 0xFF) * 4 == p:
            out.append(x)
    return out


def datarefs(p):
    al = {p, p | 0xA0000000, (p & 0x1FFFFFFF) | 0x80000000}
    return [B + i * 4 for i, v in enumerate(W) if v in al]


def main():
    print(f"image {IMG}")
    for p, what in CANDIDATES.items():
        print(f"pool {p:#010x} = {r32(p):#010x}  users {[hex(u) for u in users(p)]}"
              f"  data refs {[hex(a) for a in datarefs(p)]}\n    {what}")
    rec = 0x080D0158
    w = struct.unpack_from("<7I", d, rec - B)
    nm = (w[5] & 0x0FFFFFFF) | 0x08000000
    print(f"task record {rec:#x}: entry {w[1]:#x} pri {w[2]} stack {w[3]:#x} "
          f"at {w[4]:#x} name {d[nm - B:d.index(b'\0', nm - B)].decode()}")
    print(f"mount table: letter byte at {r32(0x08CF476C):#x}+pl*0x3fc+dev*0xa4+4,"
          f" state word at {r32(0x08CF4A38):#x}+pl*0x3fc+dev*0xa4")
    if len(sys.argv) > 1:
        pk = open(sys.argv[1], "rb").read()
        n = struct.unpack_from("<H", pk, 10)[0]
        hit = []
        for i in range(n):
            a, ln, _, _, fl, _, _ = struct.unpack_from("<IIIIHHI", pk, 0x10 + i * 24)
            if fl & 4:
                continue
            for p in CANDIDATES:
                if a < p + 4 and p < a + ln:
                    hit.append((hex(p), hex(a), ln))
        print(f"pack {sys.argv[1]}: {n} entries; runs over candidates: {hit or 'none'}")


if __name__ == "__main__":
    main()
