#!/usr/bin/env python3
"""viewengine_link3band_test.py [LOOK] -- 3-band over LINK (2026-12-16).

A track loaded over Pro DJ Link has no analysis in this deck's cache; the
LINK colour module (tools/linkrgb.py) fetches the other deck's sections into
RGB SLOT4/5/6 and, since 2026-12-16, the 3-band detail PWV7 into SLOT7.
Emulated: the cache is made "another track's" (PWAV tag cleared) and the
playing track's own PWV4/5 plus made-up PWV6/PWV7 are put in the slots.
With WAVEFORM COLOR = 3-BAND the look must take PWV7 (big waveform) and PWV6
(overview) from the LINK slots, not fall back to RGB. VE_DIR= picks a build."""
import os, struct, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
import emuinst, repro_freeze as RF, rgb_overview as RO, rgb_detail as RD   # noqa: E402,E401
V = sys.argv[1] if len(sys.argv) > 1 else "3000"
D = os.environ.get("VE_DIR", "build/viewengine")
m = Machine.load("cache/user_icbto_playing.pkl"); mem = m.mem
RF.install(m, {"core", "pads", "hc"})
s = emuinst.install(mem, V, d=D)


def run(n, keys=()):
    mem.dev.panel_frame = panl.build_frame(keys=list(keys)); m.cpu.run(limit=int(n))


def key(k): run(14e6, [k]); run(150e6)


def section(tag, body, hl):
    return tag + struct.pack(">II", hl, hl + len(body)) + struct.pack(">I", 3) + \
        struct.pack(">I", len(body) // 3) + bytes(hl - 20) + body


run(60e6); key("Browse"); key("Browse"); run(200e6)
if mem.r32(0x0BA371D4) != 1: key("Back")
mem.w8(RO.MODE_ADDR, 2)                  # 3-BAND
run(150e6)
st = lambda t: print(f"  [{t}] mode {mem.r32(0x0BA371D4)} src7 {mem.r32(s['ve_src7'])} src6 {mem.r32(s['ve_src6'])} "
                     f"ok7 {mem.r32(s['ve_ok7'])} same_fail {mem.r32(s['ve_same_fail'])} "
                     f"slot5 {mem.r32(RO.SLOT5):#x} slot4 {mem.r32(RO.SLOT4):#x} len150 {mem.r32(0x0BA3C050)}", flush=True)
st("local, before")
n150 = mem.r32(0x0BA3C050)               # track length, 1/150 s = PWV5 entries
assert mem.r32(RO.SLOT5) == int.from_bytes(b"PWV5", "little"), "no RGB copy to start from"
# the LINK slots: this track's own PWV4/PWV5 are already there; add 3-band
body7 = bytes(((i * 7) % 200, (i * 13) % 180, (i * 3) % 220)[k] for i in range(n150) for k in range(3))
body6 = bytes(((i * 5) % 200, (i * 11) % 180, (i * 2) % 220)[k] for i in range(1200) for k in range(3))
for a, sec in ((RD.SLOT7, section(b"PWV7", body7, 24)), (RO.SLOT6, section(b"PWV6", body6, 20))):
    for i in range(0, len(sec), 4):
        mem.w32(a + i, int.from_bytes(sec[i:i + 4].ljust(4, b"\0"), "little"))
ctx = mem.r32(0x09826BE4)
mem.w32(ctx + 0xD9C, 0)                  # the cache now holds "another track"
mem.w32(RO.SLOT5 + 0, int.from_bytes(b"PWV5", "little"))
for _ in range(2):                       # a new-track check (the look re-reads every 16th screen)
    mem.w32(s["ve_trk_hash"], 0); run(100e6); st("after LINK setup")
src7, src6 = mem.r32(s["ve_src7"]), mem.r32(s["ve_src6"])
print(f"  big waveform from PWV{src7 or '-'}, overview from PWV{src6 or '-'} "
      f"(want 7 and 6; ve_same_fail {mem.r32(s['ve_same_fail'])})")
ok = src7 == 7 and src6 == 6
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(not ok)
