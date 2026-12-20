#!/usr/bin/env python3
"""looks_file.py -- the looks for UTILITY > SCREEN LOOK, one file for the stick.

    looks_file.py OUT.BIN [LOOK ...]     all built-in looks; more design .json files
                                         can be named (then only those named go in)
    looks_file.py --stick /Volumes/X [LOOK ...]   writes X/XDJMODS/LOOKS.BIN

Read by tools/utility/ut.c: 16-B head {"XDJL", 1, n, 0}, n x 32 B {name[16],
at, length, sum, 0}; each look = its 24-word table + the packed screens."""
import os
import struct
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE, os.path.join(HERE, "viewengine")]
import viewengine_apply as A             # noqa: E402

MAXL = 24


def build(looks=None):
    looks = list(looks or (list(A.NAMES) + [n + "+day" for n in A.NAMES]))   # each look also light (day mode)
    assert len(looks) <= MAXL, "too many looks for one file"
    head, body = struct.pack("<4sIII", b"XDJL", 1, len(looks), 0), b""
    at = 16 + 32 * len(looks)
    for v in looks:
        pack, rows = A.screens(v)
        one = rows + pack
        head += struct.pack("<16sIIII", A.look_name(v), at + len(body), len(one),
                            A.checksum(rows) ^ A.checksum(pack), 0)
        body += one + b"\0" * (-len(one) % 32)
        print(f"  {v}: {len(one) // 1024} KB", flush=True)
    return head + body


def main():
    a = sys.argv[1:]
    if a[:1] == ["--stick"]:
        if not os.path.isdir(a[1]):
            sys.exit(f"FAIL: no stick at {a[1]}")
        out, looks = os.path.join(a[1], "XDJMODS", "LOOKS.BIN"), a[2:]
        os.makedirs(os.path.dirname(out), exist_ok=True)
    elif a:
        out, looks = a[0], a[1:]
    else:
        sys.exit(__doc__)
    data = build(looks)
    with open(out + ".new", "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(out + ".new", out)
    assert open(out, "rb").read() == data
    print(f"RESULT: PASS - {out} ({len(data) // 1024} KB)")


if __name__ == "__main__":
    main()
