#!/usr/bin/env python3
"""pairs.py STICK [OUT] -- "goes well with": which tracks were mixed one after the
other, from the play history the deck itself keeps on the stick (read only).
-> the table SMART reads (tools/trackfilter/tf.c PAIRS): {"PAIR", n, then
playing track << 16 | other track}, both ways round, the most often mixed first.
  pairs_table(stick) -> (bytes, number of pairs)"""
import collections
import os
import struct
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, ".."), HERE]
HOME, MAX = 0x0996B600, 1090            # behind MY SET's rows; ends below 0x0996C730 (deck-free)


def pairs_table(stick):
    from studio import stickcheck as K
    db = K._pdb(stick)
    have = {t.id for t in db.tracks}
    sets = collections.defaultdict(list)
    for h in db.history_entries:
        sets[h.playlist_id].append((h.entry_index, h.track_id))
    n = collections.Counter()
    for es in sets.values():
        ids = [t for _, t in sorted(es)]
        for a, b in zip(ids, ids[1:]):
            if a != b and a in have and b in have and max(a, b) < 65536:
                n[min(a, b), max(a, b)] += 1
    out = []
    for (a, b), _ in n.most_common(MAX // 2):
        out += [a << 16 | b, b << 16 | a]
    return struct.pack("<4sI", b"PAIR", len(out)) + struct.pack(f"<{len(out)}I", *out), len(out) // 2


if __name__ == "__main__":
    data, k = pairs_table(sys.argv[1])
    if len(sys.argv) > 2:
        open(sys.argv[2], "wb").write(data)
    print(f"{k} pairs, {len(data)} bytes")
