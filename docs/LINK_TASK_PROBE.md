# LINK read probe — how to run it and how to read it (2026-11-25)

Purpose: find out **which task id the stems hook sees** when the peer deck
reads a track from this deck over LINK. The reader gate in `sm_fread` only
works if that id is the LINK task (22/84-86/89/92-94), not the player's
`RdMngExeUSB_TASK` (90).

The build is RAM-only and read-only apart from the usual module install. The
probe itself (`tools/stems_probe.py`) only reads.

## Build and install

```
STEMS_BUILD=clean .venv/bin/python tools/stems_apply.py
```

Installs the module in the `0x0983xxxx` cave, arms the read hook, and (now)
blocks the known LINK-side tasks before the first adoption. It does **not**
write the preview-hash boot latch by default (see below). Revert with
`tools/stems_apply.py --revert` or a power cycle.

Pacing: one shell session. Do not chain installs.

## The test

1. Power-cycle the deck, install as above (deck idle, no track playing).
2. Load a STEMS track on this deck (deck 1), and let the **other deck play
   that same track from deck 1's stick over LINK** — the setup that failed.
3. While the peer is playing, run, in one shell session:

```
.venv/bin/python tools/stems_probe.py
```

   (single open; the script drains and closes. Run it once, not repeatedly.)

## What it prints

```
mask .. {'switch': .., 'foreign': .., 'taskrej': .., 'srvrej': .., 'bootrej': .., 'curfp': .., ...}
  foreign reads: 21 (cur_fp 0xa4fedec, boot latch 0x0, blocked by it 0)
     7: task  90  fp 0x0a4fedec  pos 577536   n 8192  candidate
     8: task  90  fp 0x0a4fedec  pos 602112   n 8192  ADOPTED
    17: task  22  fp 0x0b3d0000  pos 837428   n 9408  TASK REJECTED
```

Each line is one read of a handle that was **not** the player's at that
moment: `task` (current-task byte), `fp` (handle), `pos` (file position),
`n` (bytes), and why it was not mixed:

| why | meaning |
|---|---|
| `not armed` | after an adoption; a different handle is simply passed through |
| `TASK REJECTED` | the reader's task differs from the player's — **this is the gate working** |
| `candidate` | read of a new handle before it is adopted (first 7 reads) |
| `ADOPTED` | this read took the handle as the player's — a second one with a different `fp` is a steal |
| `boot latch` | optional preview latch refused it (off unless enabled) |
| `SERVER TASK (boot)` | a known LINK task read before the player was known — refused |

The ring holds the last 32 such reads; `foreign reads: N` is the total.

## How to read the result

* Peer lines show **task 22 / 84-86 / 89 / 92-94** and `TASK REJECTED`:
  the gate sees the server task. Send the whole output; this confirms the fix.
* Peer lines show **task 90** and `ADOPTED` (or `candidate` then `ADOPTED`)
  with an `fp` different from `cur_fp`: the file service is executing in the
  player's read-manager task. The task gate cannot separate them; the fix has
  to move to **handle provenance** (which client the read request belongs to).
* **No** foreign reads at all while the peer plays, and `hits` still climbs:
  the peer's bytes never reach this hook. The stems heard on deck 2 then come
  from streamed audio (`Streamd`), not file bytes, and no reader gate can fix
  that.
* `srvrej` climbing and `switch` flat at boot = the server-task block worked.
  `bootrej` climbing = the opt-in preview latch is on and is blocking.

Please send: the full line, and the `switch / foreign / taskrej / srvrej /
bootrej / curfp` counters.

## The boot latch (off by default)

`STEMS_BOOT_LATCH=1 .venv/bin/python tools/stems_apply.py` also writes the
FNV of the first 32 preview bytes at install and refuses adoption while the
preview is still exactly that. **Not enabled:** in the emulator the first
track load left the preview at zero (mode 2) and all 699 reads were blocked,
so the mute would never arm. The default boot guard is the task blocklist,
which cannot block the player (unknown ids are allowed). Enable the latch
only to test the preview signal on a deck; if `bootrej` keeps climbing while
a track is loaded, revert it.

## Ids are firmware-specific

The blocklist (22, 84-86, 89, 92-94) comes from the 700 fw 1.15 task table
(`docs/TASK_TABLE.md`). On another firmware, unknown ids pass through (the
mute stays safe) and the boot window reopens; the probe would show it.
