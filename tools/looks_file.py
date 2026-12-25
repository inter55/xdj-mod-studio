#!/usr/bin/env python3
"""looks_file.py -- the looks for UTILITY > SCREEN LOOK, one file for the stick.

    looks_file.py OUT.BIN [LOOK ...]     all built-in looks; more design .json files
                                         can be named (then only those named go in)
    looks_file.py --stick /Volumes/X [LOOK ...]   writes X/XDJMODS/LOOKS.BIN

--own DESIGN.json (repeatable) adds a design to the built-in looks;
--bands ff2020-ffa000-40c0ff = own low / mid / high waveform colours in them;
--meter stock = the beat rulers like the deck's own phase meter.

Read by tools/utility/ut.c: 16-B head {"XDJL", 1, n, 0}, n x 32 B {name[16],
at, length, sum, 0}; each look = its 24-word table + the packed screens."""
import os
import struct
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE, os.path.join(HERE, "viewengine")]
import viewengine_apply as A             # noqa: E402

MAXL = 24


def build(looks=None, own=(), bands=""):
    """own: design files to add; one that doesn't fit the deck is left out"""
    b = "@" + bands if bands else ""                                       # the user's waveform colours
    looks = list(looks or ([n + b for n in A.NAMES] + [n + b + "+day" for n in A.NAMES]))   # each look also light (day mode)
    done = {}
    for v in own:
        try:
            done[v] = A.screens(v)
            looks.append(v)
        except (SystemExit, ValueError, KeyError) as e:
            print(f"  {A.look_name(v).rstrip(bytes(1)).decode()}: left out ({e})", flush=True)
    assert len(looks) <= MAXL, "too many looks for one file"
    head, body = struct.pack("<4sIII", b"XDJL", 1, len(looks), 0), b""
    at = 16 + 32 * len(looks)
    for v in looks:
        pack, rows = done.get(v) or A.screens(v)
        one = rows + pack
        head += struct.pack("<16sIIII", A.look_name(v), at + len(body), len(one),
                            A.checksum(rows) ^ A.checksum(pack), 0)
        body += one + b"\0" * (-len(one) % 32)
        print(f"  {os.path.basename(v)}: {len(one) // 1024} KB", flush=True)
    return head + body


def main():
    a = sys.argv[1:]
    own = [a[i + 1] for i in range(len(a) - 1) if a[i] == "--own"]
    a = [x for i, x in enumerate(a) if x != "--own" and (i == 0 or a[i - 1] != "--own")]
    bands = a[a.index("--bands") + 1] if "--bands" in a else ""
    if bands:
        a = [x for i, x in enumerate(a) if x != "--bands" and (i == 0 or a[i - 1] != "--bands")]
    if "--meter" in a:
        i = a.index("--meter")
        os.environ["XDJ_METER"] = a[i + 1]
        del a[i:i + 2]
    if a[:1] == ["--stick"]:
        if not os.path.isdir(a[1]):
            sys.exit(f"FAIL: no stick at {a[1]}")
        out, looks = os.path.join(a[1], "XDJMODS", "LOOKS.BIN"), a[2:]
        os.makedirs(os.path.dirname(out), exist_ok=True)
    elif a:
        out, looks = a[0], a[1:]
    else:
        sys.exit(__doc__)
    data = build(looks, own, bands)
    with open(out + ".new", "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(out + ".new", out)
    assert open(out, "rb").read() == data
    print(f"RESULT: PASS - {out} ({len(data) // 1024} KB)")


if __name__ == "__main__":
    main()
