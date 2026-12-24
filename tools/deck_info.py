#!/usr/bin/env python3
"""deck_info.py [--json] -- READ-ONLY: what is on the connected XDJ-700.

One cable session, nothing written. Reports:
  version   the firmware number UTILITY shows (version record, RAM 0x08000740)
  reader    none | stick (USB-stick mods file) | stick+link (also over LINK)
  live      mods running right now (cable install or stick pack this power-on,
            or baked into a flashed update)
  next      the number a new update file needs (one higher than now)
Used by Studio's "Check my deck" (firmware detection, 2.1).
"""
import json
import os
import struct
import sys
sys.path[:0] = [".", "tools"]

VERSION_REC = 0x08000700           # "PIONEER DJ ... XDJ-700 ... 1.15 ... 20241002"
LD_HEAD = 0x09890000               # stick loader base (ldentry.S; deck-proven home)
LDR2 = 0x3252444C                  # 'LDR2'
MOUNT_POOL = 0x08DE39A4            # mount-open pool the loader is armed on
LINK_POOL = 0x08D7A24C             # LINK mount-table setter pool
OV_POOL, OV_STOCK = 0x08DBC5C8, 0x08C2C984   # overview painter release (every mod set hooks it)


def read_info(r32, rbytes):
    rec = rbytes(VERSION_REC, 0x60)
    parts = [p.strip() for p in rec.split(b"\x00") if p.strip()]
    model = next((p.decode("ascii", "replace") for p in parts if p.startswith(b"XDJ")), "?")
    ver = next((p.decode() for p in parts if len(p) == 4 and p[:1].isdigit() and p[1:2] == b"."), "?")
    reader = "none"
    if r32(LD_HEAD) == LDR2 and r32(MOUNT_POOL) == r32(LD_HEAD + 4):
        reader = "stick+link" if r32(LD_HEAD + 12) and r32(LINK_POOL) == r32(LD_HEAD + 12) else "stick"
    live = r32(OV_POOL) != OV_STOCK
    nxt = "?"
    if ver != "?":
        nxt = f"{int(ver[0])}.{int(ver[2:]) + 1:02d}" if ver != "1.15" else "1.16"
    return {"model": model, "version": ver, "reader": reader, "live": live, "next": nxt}


def read_settings(r32, r8):
    """UTILITY choices + look of a deck with our mods running, else {} """
    import start_settings as SS
    try:
        d = SS.from_deck(r32, r8)
    except (OSError, KeyError):              # no module symbols here
        return {}
    if not d:
        return {}
    out = {"start": d, "look": ""}
    if r32(0x09A00000) == 0x31304556 and r32(0x09A00000 + 20) and r32(r32(0x09A00000 + 20)) & 1:
        at = r32(0x09A00000 + 36)
        out["look"] = bytes(r8(at + i) for i in range(16)).split(b"\0")[0].decode("ascii", "replace")
    import rgb_overview as RO
    out["wave"] = {v: k for k, v in RO.MODES.items()}.get(r8(RO.MODE_ADDR), "")
    return out


def say(i):
    rd = {"none": "no stick reader (a mods file on a stick is ignored)",
          "stick": "the stick reader (mods file on a stick works; not over LINK)",
          "stick+link": "the stick reader, also over LINK"}[i["reader"]]
    return (f"{i['model']} firmware {i['version']}, {rd}; mods running now: "
            f"{'yes' if i['live'] else 'no'}. A new update file needs number {i['next']} or higher.")


def main():
    import hid
    from xdj700_usb_shell import PIONEER_VID, open_deck, drain
    from rgb_overview_apply import br, send
    c = [d for d in hid.enumerate() if d["vendor_id"] == PIONEER_VID and d["usage"] == 0x01]
    if not c:
        print(json.dumps({"error": "no deck on USB"}) if "--json" in sys.argv else "no deck on USB")
        return 1
    h = open_deck(PIONEER_VID, c[0]["product_id"], 0x01)
    try:
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)

        def rbytes(a, n):
            out = b""
            while len(out) < n:
                k = min(32, n - len(out))
                out += bytes(br(h, a + len(out), k))
            return out

        def r32(a):
            return struct.unpack("<I", rbytes(a, 4))[0]
        i = read_info(r32, rbytes)
        if i["live"]:
            i["settings"] = read_settings(r32, lambda a: rbytes(a & ~3, 4)[a & 3])
    finally:
        h.close()
    print(json.dumps(i) if "--json" in sys.argv else say(i))
    return 0


if __name__ == "__main__":
    sys.exit(main())
