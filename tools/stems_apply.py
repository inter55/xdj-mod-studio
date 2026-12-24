#!/usr/bin/env python3
"""stems_apply.py [--revert] -- live STEM mute/solo on the DECK
(tools/stems/sm.c; emulator PASS: tools/stems_emu_test.py masks 0/5/14).
RAM only, reboot = stock. NOT YET RUN ON HARDWARE.

Needs the PERFORM pads (their STEMS tab owns the mute mask) and works on
STEMS-4 files made by Mod Studio / tools/stems4.py. Chains on the media
server's audio read (pool 0x08D5FFA8) in front of whatever is there (the
version switcher or the stock read), so key/stem versions keep working.

  (no flag)  read the whole area first (foreign-data check), write code +
             zeroed work area (32-bit bursts, each read back), then arm:
             sm_prev = live hook, one atomic LW of the pool word, verify.
  --revert   pool back to the hook it chained.
"""
import os
import struct
import subprocess
import sys

sys.path[:0] = [".", "tools"]
HOOK = 0x08D5FFA8
POLL = 0x08C1D56C            # player task's buffer-level poll (fast mute trigger)
POLL_ACC = 0x08BF2BCC        # its stock value: the host-port read accessor
DIRECT = 0x08DDFFD4          # the media API's direct USB read slot (also fread)
FREAD = 0x08C61A6C
PREVIEW = 0x0BA3BCCC         # loaded track's overview data (boot: zeros)
OUT = "build/stems"
# 2026-11-16: three builds of the same module (STEMS_BUILD=name picks one;
# an explicit SM_CFLAGS in the environment still wins):
#   clean   short read-ahead only: mute heard ~4.5 s after the tap,
#           the audio chip's memory is never touched
#   stock   no short read-ahead: the 1.0/1.1 read path, ~30 s -- the fallback
#   (1.2 default = clean: deck 2026-11-23 mute + unmute ~5 s, no crackle)
#   instant clean + the rewrite of the chip's buffered audio, STARTING AT THE
#           PLAYHEAD (8 blocks = 0.1 s ahead) and paced 2 ms/block: the blocks
#           the chip plays next are rewritten first, so the mute is heard in
#           ~0.1 s instead of DR_FIRST/75 s. Needs the pass to outrun playback
#           (~7 ms/block vs playback's 13.3 ms); emulator gate 2026-11-17.
#   fast    the old instant start (40 blocks = 0.5 s ahead, 2 ms pace),
#           kept for comparison: emulator 0.52 s -- that 0.52 s was DR_FIRST
#           itself, not the rewrite speed.
#   NOTE: both DR builds keep -DSM_AHEAD=340u. The read-ahead bounds the
#   window the rewrite has to cover (4.5 s); without it the rewrite faces the
#   deck's whole ~20 s buffer and cannot win.
BUILDS = {"clean": "-DSM_AHEAD=340u", "stock": "-DSM_AHEAD=0u",
          "instant": "-DSM_AHEAD=340u -DSM_DR -DDR_FIRST=8u -DDR_PACE_MS=2u",
          "fast": "-DSM_AHEAD=340u -DSM_DR -DDR_PACE_MS=2u -DDR_FIRST=40u",
          # 2026-11-24 (1.3 candidate, deck-untested): the rewrite runs on the
          # MEDIA task inside the read-ahead wait (no player-task poll hook),
          # one block per turn + 1 ms yield, reads held until the pass is 1 s
          # ahead (never below 300 blocks). Emulator: see STEMS_MUTE_LATENCY.md.
          "media": "-DSM_AHEAD=340u -DSM_MEDIA -DSM_RDSUB -DPCN=8u -DDR_FIRST=8u -DDR_PACE_MS=0u",
          # 2026-11-29: the deck tuning run (11-24) -- lead 8 overtaken 4/19
          # taps, 24 overtaken 0 but ~1 s late, 16 faster but glitched; 20 =
          # the one left to try, now as its own build (no byte patch)
          "media20": "-DSM_AHEAD=340u -DSM_MEDIA -DSM_RDSUB -DPCN=8u -DDR_FIRST=20u -DDR_PACE_MS=0u",
          # 2026-12-23: the new mix is read into RAM first, then written from
          # just ahead of playback (sm.c SM_CHUNK)
          "chunk": "-DSM_AHEAD=340u -DSM_MEDIA -DSM_CHUNK -DDR_FIRST=5u -DDR_PACE_MS=0u"}


def build():
    import perform_pads as PP
    env = dict(os.environ, PMASK=hex(PP.PMASK))
    # 2026-11-29 deck (<deck serial>): media20 = instant most taps, <=1 s at
    # worst, 1 overtaken in 12 taps, 5.5 ms/block -- user: "the best we can
    # do". clean (1.2, ~5 s) stays available as STEMS_BUILD=clean.
    # 2026-12-23: chunk (emulator only so far); STEMS_BUILD=media20 = 1.3-2.1
    which = os.environ.get("STEMS_BUILD", "chunk")
    if which not in BUILDS:
        sys.exit(f"STEMS_BUILD={which}: use one of {', '.join(BUILDS)}")
    env.setdefault("SM_CFLAGS", BUILDS[which])
    print(f"stems build: {which if 'SM_CFLAGS' not in os.environ else 'custom'} "
          f"({env['SM_CFLAGS'] or 'default flags'})")
    import shbuild
    shbuild.build("tools/stems/build.sh", [f"{OUT}/sm.bin", f"{OUT}/sm.syms"], env)
    s = {}
    for line in open(f"{OUT}/sm.syms"):
        a, _, n = line.split()
        s[n.lstrip("_")] = int(a, 16)
    return open(f"{OUT}/sm.bin", "rb").read(), s


def entry():
    """address the stems engine puts in the read slots (tools/flac_apply.py
    chains to it)"""
    if not os.path.exists(f"{OUT}/sm.syms"):
        build()
    for line in open(f"{OUT}/sm.syms"):
        a, _, n = line.split()
        if n.lstrip("_") == "sm_fread":
            return int(a, 16)
    raise KeyError("sm_fread")


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    img, s = build()
    base, end, entry = s["sm_table"], s["end"], s["sm_fread"]
    import hid
    import fastload
    import perform_pads as PP
    from xdj700_usb_shell import PIONEER_VID, open_deck, drain
    from rgb_overview_apply import br, send

    def rd32(h, a):
        return struct.unpack("<I", bytes(br(h, a, 4)))[0]

    def lw(h, addr, val):
        q = f"{addr:x},{val:x}LW".encode() + b"\r\x00"
        h.write(q + b"\x00" * (26 - len(q)))
        drain(h, 0.5)

    c = [d for d in hid.enumerate() if d["vendor_id"] == PIONEER_VID and d["usage"] == 1]
    if len(c) != 1:
        sys.exit(f"found {len(c)} shell interface(s)")
    h = open_deck(PIONEER_VID, c[0]["product_id"], 1)
    try:
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)
        live = rd32(h, HOOK)
        print(f"audio read hook = {live:#x} (ours {entry:#x})")
        poll = s.get("sm_poll_entry", 0)

        def arm_poll():
            """fast trigger: the poll pool -> sm_poll (only from stock).
            Only the instant build does anything there: the other builds
            leave the player task's poll untouched (2026-11-16)."""
            if "sm_drblk" not in s or "sm_poll_entry" not in s:
                return False            # clean/stock, or media (no poll hook)
            pv = rd32(h, POLL)
            if pv == poll:
                return True
            if pv != POLL_ACC:
                print(f"poll pool {pv:#x} not stock - fast trigger left off "
                      f"(mutes still work, at read-burst speed)")
                return False
            lw(h, POLL, poll)
            if rd32(h, POLL) != poll:
                lw(h, POLL, POLL_ACC)
                print("poll pool verify failed - restored, fast trigger off")
                return False
            return True

        if arg == "--revert":
            if poll and rd32(h, POLL) == poll:
                lw(h, POLL, POLL_ACC)
                if rd32(h, POLL) != POLL_ACC:
                    sys.exit("FAIL: poll pool not restored - REBOOT the deck")
            if live != entry:
                print("not armed - nothing to do")
                return 0
            prev = rd32(h, s["sm_prev"])
            if rd32(h, DIRECT) == entry:
                lw(h, DIRECT, FREAD)
            lw(h, HOOK, prev)
            if rd32(h, HOOK) != prev:
                sys.exit("FAIL: hook not restored - REBOOT the deck")
            print(f"RESULT: reverted (hook = {prev:#x})")
            return 0
        if live == entry:
            arm_poll()
            print("RESULT: PASS (already armed)")
            return 0
        if not (0x08000000 <= live < 0x10000000):
            sys.exit(f"FAIL: unexpected audio read hook {live:#x} - nothing written")
        if rd32(h, PP.PC0) == 0:
            sys.exit("REFUSED: PERFORM pads not installed (they hold the STEMS mask)")
        want = bytearray(img) + bytes(max(0, end - base - len(img)))
        po = s["sm_prev"] - base
        want[po:po + 4] = struct.pack("<I", live)
        left = fastload.install_region(h, base, bytes(want), fastload.SESSION_BUDGET,
                                       allow_live=range(s["sm_prev"], s["sm_prev"] + 4))
        if left:
            print(f"RESULT: PARTIAL ({left} B left) - run again")
            return 0
        if fastload.arm_later():
            print("code complete - run again to arm (fresh short session)")
            return 0
        # 2026-11-25 boot latch: remember the idle preview so a read that
        # arrives before the first track load cannot adopt (one 32-B BR).
        # Opt-in only: 2026-11-25 the emulator's first track load left the
        # preview at zero, so this latch blocked all 699 reads (mute never
        # armed). The boot race is covered by the module's server-task
        # block; enable this only to test the preview signal on a deck.
        if "sm_boot_hash" in s and os.environ.get("STEMS_BOOT_LATCH") == "1":
            raw = bytes(br(h, PREVIEW, 32))
            if len(raw) != 32:
                sys.exit(f"FAIL: boot latch read {len(raw)}/32 B - not armed")
            hh = 2166136261
            for i in range(0, 32, 4):
                hh = ((hh ^ int.from_bytes(raw[i:i + 4], "little")) * 16777619) & 0xFFFFFFFF
            baddr = s["sm_boot_hash"]
            lw(h, baddr, hh)
            got = rd32(h, baddr)
            if got != hh:
                sys.exit(f"FAIL: boot latch {got:#x} != {hh:#x} - REBOOT the deck")
            print(f"boot latch {hh:#x} (adoption waits for a track load)")
        lw(h, HOOK, entry)
        if rd32(h, HOOK) != entry:
            lw(h, HOOK, live)
            sys.exit("FAIL: hook verify - restored; REBOOT before playing")
        # 2026-10-12: on hardware the media server hook alone saw no reads;
        # route the direct read slot too (only when it is still stock --
        # the FLAC layer owns it otherwise and chains to fread itself)
        if rd32(h, DIRECT) == FREAD:
            lw(h, DIRECT, entry)
            if rd32(h, DIRECT) != entry:
                lw(h, DIRECT, FREAD)
                sys.exit("FAIL: direct slot verify - restored")
        fast = arm_poll()
        # the probe finds its symbol map by the hook address: keep this
        # build's map even if build/stems is rebuilt with other flags later
        import shutil
        import time
        shutil.copy(f"{OUT}/sm.syms", time.strftime(f"{OUT}/sm_deck_%Y-%m-%d_%H%M.syms"))
        print("RESULT: PASS - load a STEMS file; PERFORM > STEMS mutes/solos live"
              + (" (fast trigger on)" if fast else ""))
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())
