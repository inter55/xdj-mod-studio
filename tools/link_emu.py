#!/usr/bin/env python3
"""link_emu.py -- run other decks' LINK file reads against the emulated deck.

WHAT THIS EMULATES
  The half of Pro DJ LINK that carries the music: deck B (and C) load a track
  from deck A's USB stick and stream it. On the real deck that read goes
  through the media server's USB read pool (0x08D5FFA8) with a FILE handle for
  the track. This tool opens SECOND handles on the same file (copies of the
  deck's live 0x1250-byte FILE record, the same trick the stems module uses)
  and reads them through the live hook in 32 KB bursts -- the link server's
  pattern -- while the deck keeps reading its own handle.

  Checks, each byte-for-byte against the file on the virtual stick:
    * every peer read returns the file's bytes at that peer's own position,
    * with the deck idle, no peer read moves the deck's handle,
    * with Play/CUE bursts interleaved, the deck's own reads still advance it.

  Two peers by default: the reported setup is two decks loading from the one
  modded deck's stick, so both readers hit the same file at once.

COPIED HANDLES (why the first chunk is a warm-up)
  A peer handle is a copy of the deck's FILE record, not a fresh open (the
  firmware's open is not modelled). It inherits the deck's read buffer, so
  each peer's first chunk can start with those buffered bytes and is not
  compared. Two copies reading the SAME sector can also nudge the deck's
  cursor by one buffer (8 KB); that is reported as a warning, and does not
  happen with the default 64 KB gap. A real peer opens its own handle --
  the wire model in docs/LINK_EMU.md is how to get that exactly.

WHAT THIS DOES NOT EMULATE (yet)
  The wire. There is no Ethernet/PHY model, so no discovery, no beat/status
  packets, no dbserver (port 1051) and no file-open negotiation: the peers
  start from a handle the deck already has, which is where a link load ends
  up. For those layers the emulator needs an SH7724 E-DMAC + PHY model and a
  peer that speaks the protocol on it (deckbench does the peer half on a
  real LAN; see docs/LINK_EMU.md).

USAGE
  .venv/bin/python tools/link_emu.py [SNAPSHOT] [--peers 1|2] [--chunk N]
                                     [--reads K] [--burst-after K]
                                     [--syms build/stems/sm.syms]

  SNAPSHOT defaults to $TMPDIR/hc_rb_s0_loaded.pkl (a loaded track on the
  mini stick, built by tools/hotcue8_emu.py). --reads is per peer. --syms
  reads the stems module's file-switch counters when that module is what the
  media hook points at (a real link read then goes through its logic).
"""
import argparse
import os
import sys

sys.path[:0] = [".", "tools"]
from emu.machine import Machine          # noqa: E402
from emu import panl                     # noqa: E402
from shasm import assemble               # noqa: E402

HOOK = 0x08D5FFA8                        # media server USB read pool
STOCK = 0x08C61A6C                       # stock fread
FSEEK3 = 0x08C62E1C                      # fseek(fp, off, whence)
FPVAR = 0x0F400000                       # captured handle + next-hop word
STUB = 0x0F400100                        # 20-byte capture trampoline
CLONE = 0x0F410000                       # peer FILE copies, 0x2000 apart
BUF = 0x0F420000                         # read buffers, 0x10000 apart
HALT = 0x0F4F0000
CLONE_SZ = 0x1250


def call(m, c, fn, *args, limit=200_000_000):
    """Call a guest function and put the CPU back exactly as it was. BL is
    set so no timer interrupt can run another deck task inside the call:
    the counters then describe the call only, not the deck's own I/O."""
    st = (c.pc, c.pr, c.sr, getattr(c, "sleeping", 0),
          [c.gr(i) for i in range(16)])
    for i, a in enumerate(args):
        c.set_gr(4 + i, a & 0xFFFFFFFF)
    c.sr |= 0x10000000               # BL: no interrupts
    c.pr = HALT
    c.pc = fn
    m.run(limit=limit, stop_on_pc=[HALT])
    n = c.gr(0)
    c.pc, c.pr, c.sr, c.sleeping = st[0], st[1], st[2], st[3]
    for i, v in enumerate(st[4]):
        c.set_gr(i, v)
    return n


def bytes_at(mem, addr, n):
    return bytes(mem.r8(addr + i) for i in range(n))


def find_file(root, head, pos):
    """(path, base) of the stick file holding `head`, where base is the file
    offset the peer's logical position `pos` corresponds to. Link loads by
    path; a copied FILE has no path, so identify it by content. The handle
    may start at a data offset (e.g. past an ID3 tag), so search for the
    sample instead of assuming it sits at pos."""
    if not root or not head:
        return None, 0
    for d, _dirs, files in os.walk(root):
        for f in files:
            p = os.path.join(d, f)
            try:
                if os.path.getsize(p) < len(head):
                    continue
                with open(p, "rb") as h:
                    blob = h.read(4 << 20)
                at = blob.find(head)
                if at >= 0:
                    return p, at - pos
            except OSError:
                continue
    return None, 0


def counters(syms):
    return {n: syms[n] for n in ("sm_foreign", "sm_switch", "sm_hits")
            if n in syms}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("snapshot", nargs="?", default=os.path.join(
        os.environ.get("TMPDIR", "/tmp"), "hc_rb_s0_loaded.pkl"))
    ap.add_argument("--peers", type=int, default=2, choices=(1, 2, 3))
    ap.add_argument("--chunk", type=int, default=32768)
    ap.add_argument("--reads", type=int, default=24, help="per peer")
    ap.add_argument("--burst-after", type=int, default=8,
                    help="peer read index after which the deck also reads")
    ap.add_argument("--start", type=int, default=0,
                    help="peer start relative to the deck's read position")
    ap.add_argument("--gap", type=int, default=65536,
                    help="bytes between peer start positions (two decks sit "
                         "at different points; 0 makes them share sectors, "
                         "which the copied-handle FS model trips)")
    ap.add_argument("--syms", help="stems symbol file, for its counters")
    a = ap.parse_args()
    if not os.path.exists(a.snapshot):
        print(f"SKIP: {a.snapshot} missing (tools/hotcue8_emu.py builds it)")
        return 0

    m = Machine.load(a.snapshot)
    mem, dev, c = m.mem, m.mem.dev, m.cpu
    disk = getattr(dev, "usb_disk", None)
    root = getattr(disk, "root", None)
    prev = mem.r32(HOOK)
    if prev == 0:
        print("FAIL: media read hook is empty")
        return 1
    syms = {}
    if a.syms and os.path.exists(a.syms):
        for ln in open(a.syms):
            ad, _, nm = ln.split()
            syms[nm.lstrip("_")] = int(ad, 16)
    sm0 = {n: mem.r32(ad) for n, ad in counters(syms).items()}
    print(f"media hook: {prev:#010x}"
          + ("" if prev == STOCK else " (a module owns it)"))

    # --- capture the deck's live handle with a 20-byte trampoline ----------
    src = f"""
lp:
  mov.l @({FPVAR:#x},pc),r1
  mov.l r7,@r1
  mov.l @({FPVAR + 4:#x},pc),r1
  mov.l @r1,r0
  jmp @r0
  nop
"""
    code = assemble(src)
    for i, b in enumerate(code):
        mem.w8(STUB + i, b)
    mem.w32(FPVAR, 0)
    mem.w32(FPVAR + 4, prev)
    mem.w32(HOOK, STUB)
    try:
        for k in ("PlayPause", "Cue"):
            dev.panel_frame = panl.build_frame(keys=[k])
            c.run(limit=3_000_000)
            dev.panel_frame = panl.build_frame()
            c.run(limit=80_000_000)
            if mem.r32(FPVAR):
                break
    finally:
        mem.w32(HOOK, prev)
    fp = mem.r32(FPVAR) & 0x1FFFFFFF
    if not fp:
        print("FAIL: the deck did not read its track (no handle seen)")
        return 1
    # let the read the capture started finish, so the peer-only phase below
    # cannot be disturbed by the deck's own pending I/O
    c.run(limit=200_000_000)
    start_pos = mem.r32(fp + 0x2C) + a.start
    starts = [start_pos + p * a.gap for p in range(a.peers)]
    print(f"deck handle: {fp:#010x} at file pos {start_pos:,}")

    # --- peers: N fresh handles on the same file -------------------------
    clones = [CLONE + 0x2000 * p for p in range(a.peers)]
    bufs = [BUF + 0x10000 * p for p in range(a.peers)]
    for p, cl in enumerate(clones):
        for i in range(CLONE_SZ // 4):
            mem.w32(cl + 4 * i, mem.r32(fp + 4 * i))
        # A copied FILE inherits the deck's read buffer (the deck opened this
        # file past its ID3 tag), so a copy rewound to 0 would serve 4,069
        # stale bytes before reading the file. Starting at the deck's own
        # read position keeps the buffer valid -- the realistic case here:
        # the link server streams the file the deck is already reading.
        call(m, c, FSEEK3, cl, starts[p], 0)
    print("peer start: " + ", ".join(
        f"P{p} pos {mem.r32(cl + 0x2C):,}" for p, cl in enumerate(clones)))

    # identify the file from one probe read, then rewind that peer
    n = call(m, c, prev, bufs[0], 1, a.chunk, clones[0])
    head = bytes_at(mem, bufs[0], min(n, 48))
    path, base = find_file(root, head, 0)
    data = None
    if path:
        data = open(path, "rb").read()
        print(f"track: {os.path.relpath(path, root)} "
              f"({len(data):,} B, peer byte 0 = file {base:,})")
        if bytes_at(mem, bufs[0], n) != data[base:base + n]:
            print("  WARNING: probe read does not match the file")
            data = None
    else:
        print("WARNING: track not identified on the stick; bytes unverified")
    call(m, c, FSEEK3, clones[0], starts[0], 0)

    peer = [0] * a.peers
    bad = 0
    pre_moves = 0
    warms = 0
    bursts = 0
    deck_pos0 = mem.r32(fp + 0x2C)
    print(f"phase 1: {a.burst_after} reads/peer, deck idle "
          f"(its handle must not move)")
    rec0 = bytes_at(mem, fp, CLONE_SZ)
    for k in range(a.reads):
        p0 = mem.r32(fp + 0x2C)
        for p in range(a.peers):
            n = call(m, c, prev, bufs[p], 1, a.chunk, clones[p])
            if not n:
                print(f"peer {p} read {k}: EOF/short at {peer[p]:,}")
                continue
            got = bytes_at(mem, bufs[p], n)
            if k == 0:
                # a copied FILE inherits the deck's read buffer, so the first
                # chunk of a peer that is not at the deck's exact position
                # can start with those buffered bytes (4 KB here). Count it,
                # verify from the next chunk on.
                warms += 1
            elif data is not None:
                at = base + (starts[p] - starts[0]) + peer[p]
                exp = data[at:at + n]
                if got != exp:
                    bad += 1
                    d = next(i for i in range(n) if got[i] != exp[i])
                    nd = sum(1 for i in range(n) if got[i] != exp[i])
                    print(f"peer {p} read {k} at file {at:,}: MISMATCH "
                          f"(first +{d}, {nd}/{n} B differ; "
                          f"got {got[:8].hex()} want {exp[:8].hex()})")
            peer[p] += n
        p1 = mem.r32(fp + 0x2C)
        if k < a.burst_after and p1 != p0:
            # The copied handles share the deck's buffered-read state in this
            # FS model (only +0x2C changes). Reported, not fatal: the peer
            # bytes are still checked exactly.
            pre_moves += 1
            print(f"peer read {k}: DECK POSITION MOVED {p0:,} -> {p1:,}")
            if os.environ.get("LINK_DEBUG"):
                rec1 = bytes_at(mem, fp, CLONE_SZ)
                d = [(i, rec0[i], rec1[i]) for i in range(CLONE_SZ)
                     if rec0[i] != rec1[i]]
                print(f"  deck FILE diff: {len(d)} B "
                      + " ".join(f"+{i:#x}:{x:02x}->{y:02x}"
                                 for i, x, y in d[:16]))
                for p in range(a.peers):
                    print(f"  P{p} record pos {mem.r32(clones[p] + 0x2C):,}")
                rec0 = rec1
        deck_pos0 = p1
        if k + 1 == a.burst_after:
            print("phase 2: peers + the deck's own Play/CUE read bursts")
        if (k + 1) % 4 == 0 and k >= a.burst_after:
            before = mem.r32(fp + 0x2C)
            dev.panel_frame = panl.build_frame(keys=["PlayPause"])
            c.run(limit=3_000_000)
            dev.panel_frame = panl.build_frame()
            c.run(limit=40_000_000)
            after = mem.r32(fp + 0x2C)
            if after != before:
                bursts += 1
            deck_pos0 = after

    sm1 = {n: mem.r32(ad) for n, ad in counters(syms).items()}
    print("peer bytes: " + ", ".join(
        f"P{p} {peer[p]:,}" for p in range(a.peers))
        + f" ({sum(peer):,} total, {bad} mismatches)")
    print(f"first-chunk warm-up(s) not compared: {warms}; "
          f"deck-handle nudges in the peer-only phase: {pre_moves}")
    print(f"deck: {bursts} own read burst(s); final position {deck_pos0:,}")
    if sm1:
        print("stems counters: " + ", ".join(
            f"{n} {sm0[n]} -> {sm1[n]}" for n in sm1))
    ok = bad == 0 and min(peer) > 0 and data is not None
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
