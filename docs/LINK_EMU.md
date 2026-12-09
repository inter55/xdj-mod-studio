# LINK emulation: what exists, what it proves, what the wire still needs

Written 2026-11-24. Question: can the two-deck LINK problems be reproduced
without a second deck? The emulator has no network model at all (`emu/README.md`:
"Not yet: the audio DSP and the network"), so the answer is in two layers.

## 1. The data path (built today): `tools/link_emu.py`

The half of LINK that carries the music is a file read: the other deck asks
for a track, and the firmware serves it through the media server's USB read
pool `0x08D5FFA8`, with a FILE handle for the track. That is the same read
the stems module hooks.

`tools/link_emu.py` turns that into a second (and third) reader:

- it installs a 20-byte RAM trampoline on the read pool to capture the deck's
  live FILE handle (no tracer: playback runs on the fast core),
- copies the deck's 0x1250-byte FILE record per peer -- the same technique
  `tools/stems/sm.c` uses for its own reader -- and seeks each copy to its
  own start position,
- reads 32 KB bursts through the live hook (so a module on the hook, such as
  the stems mixer, sees a foreign handle exactly as it would from a link
  server), while interleaving the deck's own Play/CUE read bursts,
- checks every chunk byte-for-byte against the file on the virtual stick.

Run:

    .venv/bin/python tools/link_emu.py                # 2 peers, 24 reads each
    .venv/bin/python tools/link_emu.py --peers 1
    .venv/bin/python tools/link_emu.py --syms build/stems/sm.syms

It needs a loaded track on the mini stick (`tools/hotcue8_emu.py` builds
`$TMPDIR/hc_rb_s0_loaded.pkl`).

### Result (2026-11-24)

- 1 peer: 786,432 B served, 0 mismatches, the deck's handle never moves.
- 2 peers 64 KB apart: 1,572,864 B served, 0 mismatches, one or two 8 KB
  cursor nudges reported (see below).
- 3 peers: same byte exactness.
- The deck's own Play/CUE bursts keep advancing its own handle throughout.

So a second reader on the same stick file can be served byte-exactly while
the deck plays. The remaining LINK failures are therefore not "the deck
cannot read a file twice" -- they are about which handle the deck's own
modules consider current (the `current_file` logic in `tools/stems/sm.c`) and
about the wire protocol.

### Two artefacts of copying a FILE (not firmware bugs)

1. **Inherited read buffer.** The deck opened this file past its ID3 tag, so
   a copy's first read can begin with the deck's buffered bytes (4,069 B for
   the test MP3). The tool treats each peer's first chunk as a warm-up and
   verifies from chunk 2. A real open would have no such buffer.
2. **Same-sector nudge.** Two copies reading the *same* 32 KB sector move the
   deck's cursor by one 8 KB buffer, once. 64 KB apart it does not happen, so
   the tool's default gap is 64 KB. This is the copied-handle model showing
   through; it is reported, not treated as a failure.

Neither is evidence about hardware. The proper fix for both is a real open
(the firmware's open function), or the wire model below.

## 1b. What the link work found for the stems hook (2026-11-24)

The tester report's open question was how to tell the deck's own audio reader
from the LINK file server. The tasker answers it: its switch routine
(`0x08DFCEC2`) indexes its task table with the current-task byte at
`0x0B0E5D5C`. At every media read the emulator shows **task 90** (22/22 reads
across Play and CUE), while the idle task is 65. That byte is now the reader
gate in `tools/stems/sm.c` (`current_file()`): adoption is refused when the
running task is not the one that adopted the file, with `sm_taskrej` counting
the refusals. No id is hardcoded: the module records the player's own task at
its first adoption. `scratchpad/stems_task_test.py` proves the player adopts
and ten reads from task 65 are refused without changing `sm_switch`;
`scratchpad/stems_load_check.py` proves a real STEMS load still adopts
(`switch` 1, 91 mixed 9408-byte reads, `taskrej` 0). The player's own
`fp == cur_fp` reads are not gated, so a wrong id cannot silence the mute.
The direct slot `0x08DDFFD4` is never called in the emulator (0 calls), so
its hardware path still needs the deck check.

The task table now names the LINK side (`docs/TASK_TABLE.md`): NFSD 22
(*candidate* file server), lnkmain/lnkfrm/lnktimer 92-94, Streamd 89,
network wrappers 84-86, versus RdMngExeUSB_TASK 90 for the player. **Open:**
the NFS server also queues reads through `RdMngRcv_TASK` (91) for execution
by 90 (`0x08D62580`), and calls stock `fread` directly (`0x08D2CEB8`), so the
task id the hook sees during a LINK transfer is not yet known. The probe
build now records the last 32 foreign reads (task, fp, pos, n, why); run it
in the two-deck test as `docs/LINK_TASK_PROBE.md` describes, and only call
the reader gate a fix once that shows a server task.

## 2. The wire (not built)

Discovery (UDP 50000/50001/50002), beat/status sync, dbserver (TCP 1051) and
the link file server need the guest's TCP/IP stack to have an interface.
Today it has none: `emu/sh7724.py` only clears the E-DMAC's SWR bit
(`0x04600000`), and the firmware's Cente stack never gets a PHY, so no link
task comes up and no socket exists to hook. Emulating sockets at a syscall
boundary would need the Cente API reverse-engineered first; the cheaper route
is the hardware the firmware already drives:

- **SH7724 EtherC + E-DMAC + a PHY stub**: descriptor rings (TDLAR/RDLAR),
  TDR/RDF, ECMR, MII link-up at 100 Mbit, and the E-DMAC interrupt into the
  INTC. The guest stack then does ARP/IP/UDP/TCP itself. The register file is
  in `docs/sh7724_registers.json` (`0xA4600000`).
- **An address**: Pro DJ LINK commonly ends up on 169.254.x.x. Answer DHCP
  (the firmware has bootp strings) or let auto-IP settle.
- **A peer on that virtual wire**: a Python peer that announces itself,
  sends beats/status and answers dbserver, with a virtual Ethernet segment
  (a Unix datagram pair between two emulator instances, or a host socket).

That is a project, not an afternoon, and the emulator still has no audio
clock: after the load prebuffer the deck issues no further reads
(`tools/emu_allmods.py`), so sustained streamed playback cannot be observed
even with a wire. Burst-at-load behaviour can.

## 3. Alternatives checked

- **deckbench** (commit-collective/deckbench) is a real Pro DJ LINK test
  bench: it simulates players and a mixer, captures every packet, and can
  drive sync/master. It talks to real hardware on a LAN (or to OpenDeck on
  loopback). It cannot run this firmware, and this emulator has no interface
  for it to talk to.
- **QEMU**: the patched QEMU machine has no NIC we use, and the firmware
  expects the on-chip EtherC, so virtio-net does not help.
- **Real deck + deckbench** reproduces the two-deck cases today but needs the
  deck, which is off-limits for this work.
