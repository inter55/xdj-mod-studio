# The deck's task table, decoded (2026-11-25)

Read-only work: a checkpoint of the emulator plus the decoded firmware
(`/tmp/dec4.bin`, base `0x08000000`). No deck, no writes.

## How the table works

* Task table: `[0x08DFD1E8]` = `0x0B0E51B8`, an array of 256 TCB pointers.
* Current task id: the byte at `0x0B0E5D5C`. The tasker's switch routine
  (`0x08DFCEC2`) indexes the table with it: `tcb = table[id]`, then restores
  that task's stack.
* TCB fields used here: `+0x00` saved SP, `+0x04` state/priority/neighbour
  ids, `+0x14` stack base, `+0x18` descriptor pointer (uncached alias, e.g.
  `0xA80F3138` -> `0x080F3138`).
* The ROM holds one descriptor per task at `0x0806E7xx`-`0x080F31xx`:
  `{..., entry@+0x08, ...@+0x10, stack_base@+0x14, name_ptr@+0x18}`.
  Matching a live TCB's stack base to a descriptor names the task; e.g.
  descriptor `0x080F3138` has stack `0x0C9090C0` and name `wrap_tcp_rxevt`,
  which is live task **84**.

Scripts: `scratchpad/task_names.py` (map), `scratchpad/task_desc.py`
(descriptor scan), `scratchpad/task_table.py` (raw dump).

## Live tasks (2026-11-22 hot-cue checkpoint, 63 live)

| id | name | id | name |
|---:|---|---:|---|
| 15 | iPodRcv | 16 | JpegMgrTask |
| 17 | Polling_Export | 18 | vfs_mtp_polling |
| 19 | vfs_mtp_manage | 20 | vfs_device_stop |
| 21 | iPodMgr | 22 | **NFSD** |
| 23 | MNTD | 24 | PMAP |
| 25 | NFS_FCLOSE | 38 | glib_task |
| 53 | (OS stack-mem banner, not a task) | 64 | iPodExe |
| 65 | **gui_task** | 66 | Idle |
| 67-79 | Tot_* (CallSearch, TrackSearch, UdpVolante, MySetting, CloudGate, MInfoRenew, HotCueRec, CueWaveGet, WaveWatcher, Sentinel, Caution, Load, Main) | 80 | MON_TSK |
| 81 | SRVMOD_TSK | 82 | UpDtae_TASK |
| 83 | Backup_TASK | 84 | **wrap_tcp_rxevt** |
| 85 | **wrap_nudp_rxevt** | 86 | **wrap_dudp_rxevt** |
| 87 | DBSA_Task | 88 | DB_Client |
| 89 | **Streamd** | 90 | **RdMngExeUSB_TASK** |
| 91 | **RdMngRcv_TASK** | 92 | **lnktimer** |
| 93 | **lnkfrm** | 94 | **lnkmain** |
| 95 | tsk_SynTimeManageTsk | 96 | USBHIDI_TSK |
| 97 | USBHIDO_TSK | 98 | USBMIDI_TSK |
| 99 | USBAUD_TSK | 100 | DISSOF_TSK |
| 101 | ENASOF_TSK | 102 | USBF_TSK |
| 103 | Ui_BrowseCommTask | 104 | Ui_EventTask |
| 105 | Ui_CycleTask | 106 | M16C_Task |
| 107 | PnlCom_RcvTASK | 108 | PnlCom_SndTASK |
| 109 | PlayerTASK | 110 | tsk_DJcontDspIsr |
| 111 | tsk_DJcontTxDspDEC | 112 | tsk_DJcontTxDspPCM |
| 113 | tsk_DJcontInBufFile | 114 | tsk_DJcontInBufMngSub |
| 115 | tsk_DJcontInBufMng | 116 | tsk_DJcontMidManager |
| 117 | cmdman | 118 | Er232c |
| 119 | Rx232c | 120 | Tx232c |

## What the table shows for the stems gate

The LINK side is a stack of its own tasks, **none of them 90**:

* candidate file service: **NFSD 22** (+ MNTD 23, PMAP 24, NFS_FCLOSE 25).
  The firmware carries an NFS server; that it is the peer's file service is
  an **inference** from the task names, not proven (see below);
* LINK protocol: **lnkmain 94, lnkfrm 93, lnktimer 92**;
* audio streaming: **Streamd 89**;
* network event wrappers: **wrap_tcp_rxevt 84, wrap_nudp_rxevt 85,
  wrap_dudp_rxevt 86**.

The player's media reads are **RdMngExeUSB_TASK 90**; **RdMngRcv_TASK 91**
receives read requests. So the LINK *tasks* are distinct from 90; whether
the peer's file read executes in one of them, or in the shared read manager,
is the open question the deck probe (`docs/LINK_TASK_PROBE.md`) settles.

## But: which task is at the hook?

The task gate only works if the LINK read reaches `sm_fread` **in the LINK
task**. Static evidence is now ambiguous:

* The NFS server calls `fread` **directly** at `0x08D2CEB8`
  (stock `fread` `0x08C61A6C`), i.e. synchronously in NFSD (22) -- and
  bypasses the hooked media call at `0x08D5FD3E` entirely.
* The same NFS function also calls the read-manager API: `0x08D620F8` ->
  `0x08D631CC` -> `0x08D62580`, a 64-byte request-block function in
  `RdMngRcv_TASK`'s code. If content reads are queued there, the executor is
  `RdMngExeUSB_TASK` **90**, and the hook sees 90 for the peer too.

So one of these is true:

1. the peer's bytes never hit the hook (plain NFS `fread`) -- then the
   tester's stems on deck 2 come from **streamed audio** (`Streamd`), not
   from file bytes, and no reader gate can fix it; or
2. they are queued through `RdMngRcv` and executed by task **90** -- the
   gate is a no-op for the LINK path; or
3. a third path serves content in the server task -- the gate works.

A deck session must decide. The cheapest test: a temporary ring log in
`sm_fread` of `(task, fp, pos, n, adopted)` for non-`cur_fp` reads, then a
two-deck LINK play. The task id on the peer's reads settles it.

## First-adoption race (review)

`player_task` is learned **at the first adoption** and never re-learned. So:

* after boot, before any local track has been adopted, the gate is open:
  a LINK-side read on a STEMS file would adopt, become `cur_fp`, and every
  later player read would be refused (wrong task) -- the mute disappears
  until the next re-arm, and the peer gets this deck's mask.
* the window is narrow (the player normally reads its file during load, before
  a peer can request it) but it is real, and it is exactly the situation a
  tester hits when the deck is idle and the peer starts a track.

What is implemented (2026-11-25):

1. **Server-task block at boot (default).** Before `player_task` is known, a
   read from one of the LINK ids (22, 84-86, 89, 92-94) is refused and
   counted (`sm_srvrej`, ring why 6). Unknown ids are allowed, so a firmware
   with different ids cannot block the player; only the boot window reopens.
   Emulator: task 22 refused before any adoption, then task 90 adopts.
2. **Preview-hash latch (opt-in, `STEMS_BOOT_LATCH=1`).** The installer
   latches `FNV(first 32 preview bytes)` and the module refuses adoption
   while the preview is unchanged. **Off by default**: the emulator's first
   track load kept the preview at zero (mode 2) and all 699 reads were
   blocked -- the mute would never have armed. It needs a deck test before it
   can be trusted; if `bootrej` climbs with a track loaded, abandon it.

Not implemented: learning the task from `throttle()` (delays the mute to the
first played block), and steal-back heuristics (reintroduce the bug during
seeks).

Until the hook's task id is known (above), even the blocklist only covers a
boot race; the main LINK path may still be task 90.
