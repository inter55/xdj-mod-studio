# USB-stick mods file on a LINKed deck with no stick (1.4 research, 2026-12-02)

Status: **research only** (static analysis of fw 1.15). Nothing built, nothing
run on a deck. Evidence script: `tools/link_trigger_survey.py [PACK.BIN]`.

## In plain English

When two XDJ-700s are linked and only deck A has a stick, deck B already
"mounts" A's stick over the network by itself, then reads A's library, and
then tells its own main program "player A's USB is ready". That last moment
is a good, quiet place for our loader to look for `XDJMODS/PACK.BIN` on A's
stick and install the mods on B. It happens before you can load anything
from A's stick on B, it happens once per link-up, and none of our mods
touch the code at that spot, so the "old bytes" safety check in the mods
file is not affected. Reading the file over the network uses the same
deck functions that the LINK colour mod already uses successfully on real
decks.

What it needs: a new version of the small stick reader (`ld.bin`) with a
second entry point, a new loader update flashed on BOTH decks (once), and a
two-deck test. The QEMU emulator we use can very likely run two linked
XDJ-700s, so most of the testing can happen before anyone touches a deck.

## 1. What runs on deck B when deck A (with a stick) appears

Tot_MainTASK (task record `0x080D0158`: entry `0x08D79170`, priority 3,
**4 KB stack** at `0x0BA2C4FC`) is the deck's main "system" task. Its
receive loop (around `0x08D7940C`/`0x08D794C8`, decompiled as part of
`FUN_08D792A4`) takes messages from its mailbox and, for codes
`0x65, 0x138C, 0x3F2, 0x579, 0x57A, 0x1392, 0x42B, 0x42C, 0x13B3`, calls
the handler **`FUN_08D799FA`** with `bsr` (direct; no pointer to hook).
The deck's own Shift-JIS debug labels (decoded, refs in brackets) name the
steps:

| step | message | label (translated) | where |
| --- | --- | --- | --- |
| a | from LNKH | "NFS device property received" | `0x080C9FF0` [0x8D84D54] |
| b | `0x65`, +0x30 = 1 | "全体: NFS mount PlNo,Dev,Lett,..." | handler `0x08D79A96..`, print pool `0x08D79B9C` |
| c | `0x582` to DB mailbox `0xA8BCD88` | "NFS analysis request 全→DB" | send at `0x08D79B6C` |
| d | `0x138C` from DB | "NFS analysis finished DB→全" + "-- NFS mount complete (PlNo,Dev) --" | handler `0x08D7A14A..0x08D7A360` |

Details:

- **b (mount, msg 0x65)**: message +0x24 player number, +0x28 device kind,
  +0x2C drive letter, +0x34 PC letter, +0x30 = 1 mount / 0 unmount. For
  device 2/3/5 it calls the mount-table writer `0x08CF456E(pl, dev, letter,
  pcletter)` through pool **`0x08D79BAC`** (single user `0x08D79B08`); for
  device 4 (rekordbox PC) `0x08DE2590`. Then it posts `0x582` to the DB
  task **unconditionally** = the deck starts reading A's library by itself,
  no user action needed.
- **d (analysed, msg 0x138C)**: if message +0x2C != 0 it is the error path
  ("NFS analysis error", `0x08D7A340`). Otherwise it calls the state setter
  `0x08CF4876(pl, dev, 2)` through pool **`0x08D7A24C`** (`0x08D7A168`:
  r4 = player, r5 = device, r6 = 2), reads the UI state `0x08CF37D6()`
  through `0x08D7A270`, prints "NFS mount complete" and sets an event-flag
  bit per (player, device) with `set_flg 0x08E009AC` through `0x08D7A4F0`
  (device 3: `1 << (pl-1)`, device 2: `0x10 << (pl-1)`, device 4: 0x100/0x200,
  device 5: 0x1000).
- **Device kinds** (from that bit map and the sentinel labels "NFS先のUSB/SD
  がぶっこ抜かれた" = "the remote USB/SD was pulled"): **3 = USB, 2 = SD**,
  4 = rekordbox PC, 5 = other. Static reading, not deck-checked.
- **Mount table** (written by `0x08CF456E`, `0x08CF4876`): entry =
  `0x0A8BE6A8 + pl*0x3FC + dev*0xA4` (P2 alias); **+4 = drive letter (byte)**,
  **+8 = state word** (1 = eject request via msg 0x3F2, 2 = analysed).
  Player range < 0x45, device < 6 (setter's own bounds check).
- **Before any track load?** Yes for tracks from A's stick: B's browser
  needs A's library, which is exactly what step d reports finished. (A
  track B loads from somewhere else -- its own stick, rekordbox -- can come
  first; see the gate in the build plan.)
- **How often**: once per mount of a remote device = once per link-up of a
  peer with media, again after a stick re-insert or a re-link. Not a
  polling path.

## 2. Candidate triggers, ranked

All candidates are pool words in the image; users found by a whole-image
PC-relative scan, data refs by the P1/P2/P3 alias scan
(`tools/link_trigger_survey.py`). **None** is touched by any pack run
(checked against `build/stick/XDJMODS/PACK.BIN`, 1,099 entries) or by any
hook named in `tools/deck_session.py`, `tools/mock/verify_install.py` or
`tools/linkrgb.py` (its hooks: `0x08DDF7F4`, the 5 NFS fread pools
`0x08D5FD1C/0x08D2C474/0x08D2CFDC/0x08D2D300/0x08DDFFE4`, `0x081D8CD0`,
`0x08DC3D94`). Note: the PACK.BIN on disk predates linkrgb; re-run the
survey on a fresh pack before building.

1. **`0x08D7A24C` (= `0x08CF4876`) -- RECOMMENDED.** Users: `0x08D7A0E2`
   (msg 0x3F2, r6 = 1) and `0x08D7A168` (msg 0x138C, r6 = 2), both inside
   `FUN_08D799FA`; no data refs. The hook gets player, device and state in
   r4-r6: call the stock setter first, then act only when **r6 == 2 and
   r5 is 3 (USB) or 2 (SD)**, reading the drive letter from the mount
   table. It fires after the remote library was read successfully (the
   error path never reaches it), so NFS is known good at that moment.
2. **`0x08D79BAC` (= `0x08CF456E`), msg 0x65 mount.** Single user, gets the
   letter in r6 directly, but runs BEFORE the deck has read the remote
   library. Usable as a fallback if 1 turns out not to fire.
3. **`0x08D7A270` / `0x08D7A4F0`** (single users in the 0x138C path). No
   useful arguments (or a bit mask only); the hook would have to dig the
   player out of the caller's stack. Worse than 1.
4. **`0x08DDF7F4` (NFS open)** -- what the brief called the obvious one. It
   fires for every LINK open (incl. the DB's `/PIONEER/rekordbox` reads
   during step c), but the pack's LINK colour mod rewrites it, so the
   pack's F_OLD check would refuse the whole file; and a cable install of
   linkrgb refuses a non-stock word. Only workable with option 4b below.

### Alternatives considered (if 1 and 2 both fail on the deck)

- **4a. Chain through linkrgb at run time**: no -- on a fresh boot (the
  only time the pack can apply) linkrgb is not in RAM yet; it arrives
  *inside* the pack.
- **4b. Loader owns `0x08DDF7F4` and gives it back first**: the loader
  restores the stock word `0x08D712E8` before phase 1 of the replay, so
  F_OLD sees stock. Works for the pack, but a deck that never sees a link
  keeps a non-stock word, which blocks cable linkrgb; and the trigger then
  fires inside the DB task's own NFS open (nested file I/O). Not
  recommended.
- **4c. Periodic poll**: the only regular hooks we know (screen flush
  `0x08C92E20`, touch `0x08D5278C`) are rewritten by the pack, and doing
  network file I/O in the display path freezes the screen. Rejected.
- **4d. Pack format exclusion** (stick_pack marks loader-owned words as
  "don't check"): needs a pack rev bump and loader change for no gain over 1.

## 3. Can that context read the file over LINK?

- **Open/read API**: yes, hardware-proven by the LINK colour mod
  (`docs/LINKRGB.md`): generic fopen `0x08DDF53C(L"X:/...", "r", 0)`
  dispatches on the letter's device type (NFS: type 5 -> NFS open
  `0x08D712E8`), generic fread **`0x08DDFC96(buf, size, count, h,
  [sp] = req 0xA80B84A0)`**, fclose `0x08DDF992`. It fetched 32 KB pieces of
  `.EXT` files from the peer's stick in 64-84 ms on two real decks.
  The current loader cannot be reused as-is: it reads with **stdio fread
  `0x08C61A6C`** (USB-only) and **refuses non-type-3 handles**
  (`usb_handle()`), and it borrows the caller's mode/ctx (the new trigger
  has none -> pass linkrgb's read-mode string and ctx 0; open substitutes
  its default `0xA80B8414`).
- **Context**: Tot_MainTASK, priority 3, 4 KB stack. Two concerns:
  - *Stack*: NFS open/read depth inside this task is unmeasured (CLAUDE.md
    128: drflac blew the track-load task's stack). Run the load on a
    **private 8 KB stack** taken from the loader's own 64 KB area (the
    `tools/xflac/vfstack.S` pattern; the loader ends `0x098993A8`, the area
    to `0x098A0000`, so ~27 KB are free).
  - *Blocking*: a full pack (~320 KB) over NFS at linkrgb's measured rate
    is roughly 0.5-1 s during which the main task handles no other
    messages (they queue in its mailbox). It waits inside NFS calls, so
    lower-priority tasks keep running. Acceptable at link-up; measure it.
- Not usable for this: MYSETTING over LINK goes by UDP request to the
  other deck (labels "MySetting 外部リード要求送信 →UDP", task
  Tot_MySettingTASK), not by NFS, so the existing MYSETTING-reader trigger
  never runs for a remote stick.

## 4. What is still unknown

1. That step d really happens on its own at link-up on hardware (static
   reading says the 0x582 request is posted unconditionally). First thing
   to check in QEMU.
2. Whether msg 0x138C also fires for the deck's OWN stick (with its own
   player number). Harmless either way: the loader's `done` flag stops a
   second apply in the same boot.
3. Device-kind numbering (3 USB / 2 SD) and the mount-table layout are
   static readings.
4. NFS file names: case handling of `XDJMODS/PACK.BIN` through the peer's
   NFS server (linkrgb's paths are upper-case `PIONEER/...` and work).
5. Real duration and stack depth of the read in Tot_MainTASK.
6. A deck whose player number changes, three or four players, a laptop
   (rekordbox, device 4 -- excluded on purpose), a CDJ as the source.

## 5. Build plan

### ld.bin (tools/usbloader, -DSTICK)

- Keep `ld_open` (local stick, pool `0x08DE39A4`) exactly as it is.
- Add `ld_link(pl, dev, state)` on pool `0x08D7A24C`:
  1. call the stock setter `0x08CF4876(pl, dev, state)` first, always;
  2. return unless `state == 2`, `dev` is 3 or 2, `pl < 0x45`,
     `!ld_state.done`, and **no track loaded** (track length word
     `0x0BA3C050 == 0`, the rgb_detail gate) -- if a track is loaded, do
     nothing and wait for the next mount (do not set `done`);
  3. letter = byte at `0xA8BE6AC + pl*0x3FC + dev*0xA4`; return unless it
     is `'A'..'Z'`;
  4. switch to the private stack, build `L"<letter>:/XDJMODS/PACK.BIN"`,
     open with the read-mode string + ctx 0, accept device type 3 **or 5**,
     read with the generic fread `0x08DDFC96` + req `0xA80B84A0` in 2 KB
     chunks, parse/apply exactly as today (two-phase, F_OLD/F_ZERO), close;
  5. new counters in `ld_state` (append, keep existing offsets: `lcalls`,
     `lpl`, `ldev`, `lletter`, `lstatus`) for the probe.
- Header: append `+12 ld_link` after `+8 ld_state` in `ldentry.S` (keep
  `ld_probe` reading +4/+8 unchanged).
- NOFILE / bad header on a remote: no `done`, so a later local stick or
  another peer can still deliver the pack.

### Pack / F_OLD

No pack change: the loader's two hook words (`0x08DE39A4`, `0x08D7A24C`)
are outside every pack run. Add a guard to `stick_pack.py build()` that
refuses a run over either word (like the existing LOADER-range check), and
run `tools/link_trigger_survey.py` on every new pack.

### Loader update (flash, both decks)

`permanent_build.py --stick-loader` bakes `ld.bin` + pool `0x08DE39A4`
today; add the second pool word `0x08D7A24C -> ld_link`, check it is stock
first (like the existing stale-ld.bin refusal). Banner rule unchanged (a
1.16 deck needs 1.17). BOTH decks flash the same loader update once; only
deck A needs the stick with `XDJMODS/PACK.BIN`.

### Tests

1. **Static**: `link_trigger_survey.py` on the new pack + loader image.
2. **Old emulator (no LAN)**: call `ld_link` directly in a snapshot with a
   FolderDisk stick mounted on a letter whose device type is faked to 5 --
   proves the state/letter/gate logic, private stack, and the generic-fread
   read path; plus the existing `usbloader_pack2_test.py` must still pass.
3. **QEMU, two linked decks** (the real proof before hardware): the
   reference repo (`~/Downloads/ref/cdj-qemu-spike`) builds the XDJ-700 on
   the shared SH7724 board (`hw/cdj/boards/xdj1000/board.c`, machine
   `xdj700`), which already maps the EtherMAC model `cdj_ether_init(...,
   0x04600000)`. Two decks link over a QEMU multicast netdev
   (`-netdev socket,id=djlink,mcast=...`, `CDJ_NETDEV`), with the rig's own
   DHCP (`launcher/rig.py`, `NDECKS=2` / setup `--decks 2`). Link is marked
   "not tested yet" for the XDJ-700 in its README, but works on the
   XDJ-1000MK2 (same board code) and browsing/loading the other player's USB
   works on the NXS2. Our `emu/qemu_app.py` starts one deck with no netdev,
   so the test needs: two QEMU processes, distinct MACs (`CDJ_ETHER_MAC`)
   and player numbers, the rig's DHCP, deck 1 with the NBD stick holding
   `XDJMODS/PACK.BIN`, deck 2 with none, both booted from the
   loader-update image. Pass = deck 2's `ld_state` shows a remote load with
   `lc_applied` == pack entries, and the mods work on deck 2 (MY SETTINGS
   rows, PERFORM pads). Then: re-link (no second apply), deck 2 with a track
   loaded (gate skips), pack missing (no `done`), deck 2 with its own stick
   without a pack.
4. **deckbench** (CLAUDE.md 189) simulates Pro DJ Link status packets only;
   it does not serve a stick over NFS, so it cannot drive this test.
5. **Hardware** (only after 3): flash the loader update on both decks
   (official 1.15 on a second stick for recovery), deck A with the stick,
   deck B without, link, wait for B's LINK source to appear, check B's mods
   and `ld_probe`. Power-cycle B = stock again.

## 6. Built and emulator-tested (2026-12-02)

What changed:

- `tools/usbloader/ldentry.S`: header **+12 = `ld_link`** (was 0) and the
  `_ld_link` wrapper on pool `0x08D7A24C`: calls the stock setter
  `0x08CF4876` first with the caller's arguments, then `ld_link_c(pl, dev,
  state)` on the loader's private 8 KB stack (`ld_lstack`), returns the
  setter's result.
- `tools/usbloader/lc.c` (-DSTICK): `ld_link_c` with the gates of section 5
  (state 2, device 3/2, player < 0x45, not already applied, no track
  loaded, letter A-Z), opens `<letter>:/XDJMODS/PACK.BIN` with the generic
  fopen ("r", ctx 0), accepts device type 3 or 5, reads with the generic
  fread `0x08DDFC96` + request `0xA80B84A0`, same parser. One load at a
  time for both entries (`claim()`: test-and-set with interrupts masked).
  Status words APPENDED to `ld_state` (old 9 words keep their offsets):
  `lcalls ltries lpl ldev lletter lstatus ltype lexits`; `lstatus` =
  IDLE NOFILE BADDEV HEADER DONE TRACK ARGS LETTER BUSY SKIP.
- `ld.bin` is NOT byte-identical to the old one (new code, `ld_state` moved
  `0x09890A18 -> 0x09890BF0`, `_end 0x0989B548`, still far below
  `0x098A0000` and above linkrgb's `0x09880000`). The stick-mount entry
  behaves as before (only addition: it waits out a running LINK load).
  `tools/ld_probe.py` already reads `ld_state` from header +8; it now also
  prints the LINK pool and the LINK words when header +12 is non-zero.
- `tools/permanent_build.py` `bake_stickloader`: also arms
  `0x08D7A24C -> ld_link` after checking it is stock; boot test checks it.
- `tools/stick_pack.py build()`: refuses a run over either loader hook word.

Tests (old emulator, `cache/emu_dsp_mounted6.pkl`, real audio chip):

- Static: a pack recorded today WITH the LINK colour mod
  (`--mode rgb`, 387 runs, 289,893 B) touches `0x08DDF7F4` (the NFS-open
  pool, as expected) and none of `0x08D7A24C` / `0x08DE39A4`.
- A local stick mount never calls the hook (pc counters: the setter runs 4x
  from its other callers, `0x08D7A168` 0x).
- `tools/usbloader_link_test.py` (new): message `0x138C` posted into
  Tot_MainTASK's mailbox with the firmware's own sender `0x08D84452`; fake
  remote entry player 2 / USB with the local stick's letter. No letter ->
  LETTER, nothing written; track-length word set -> TRACK, nothing written;
  eject message (state 1) -> ignored; real message -> whole pack applied
  (387/387, 298,388 bytes exactly as the cable install wrote them), the
  stick-mount entry never ran; another message -> SKIP (no second replay);
  then a different stick (stick7.img) is inserted and its analysed track
  loads and plays (audio chip state 2, block counter advancing, sound).
  NOFILE=1: no pack -> NOFILE, `done` stays 0. RESULT: PASS both.
  Seen on the way: the deck calls the setter with state 2 a SECOND time for
  the same remote mount (the handler's remote-USB event starts another
  round); the loader skips it.
- `usbloader_pack2_test.py` (stick-mount path, new ld.bin, today's pack) and
  `usbloader_test.py` (core): see the CLAUDE.md note for the final run.

Not tested (needs either the two-deck QEMU rig or a deck):

- The NFS read itself (device type 5) through this trigger. The open/read
  calls are the LINK colour mod's, which are hardware-proven, but not from
  Tot_MainTASK and not for a 290 KB file.
- That `0x138C` really fires at link-up on hardware, how long the read
  blocks the main task, stack depth inside NFS.
- Two-deck QEMU: not feasible quickly. The reference emulator lists Pro DJ
  Link as untested for the XDJ-700, and two decks need distinct own-MAC
  addresses in RAM (`OWNMAC`/`sites.find(...)["own_mac"]`), which the
  reference has for other models but not the 700; plus its DHCP rig. That
  is its own task (find the 700's own-MAC word, run two QEMU processes on a
  multicast netdev).
