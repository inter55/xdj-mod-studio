# Tester report, 2026-11-24 -- cable install, 1.2, two decks over LINK

Source: the Italian tester (cable install, one USB stick in the modded deck,
the other deck plays from it over Pro DJ LINK). This file sorts his report
into expected behaviour, known gaps and new bugs, and names the one code path
that most likely causes the LINK failures.

He is on the **1.2 `clean` build**, not the 1.3 `media` candidate: 6-7 s to
mute is the `clean` build's normal ~5 s plus the rewrite. The `media` build
(mute heard in ~0.1 s in the emulator) has not been in his hands.

## Summary

| # | Report | Verdict | What it is |
|---|---|---|---|
| 1 | TOUCH FX says NOT INSTALLED, tab blank | **known install failure** | the screen step was skipped (or the DSP engine failed); the 1.2 app installs it with a one-line warning |
| 2 | STEMS mutes after 6-7 s, then lags or stops | **1.2 is expected; the degradation is new** | 6-7 s = `clean`; stopping after a few taps needs probe counters |
| 3 | Cue D-H coloured on the bar, pads green/orange | **fixed in the tree (emulator PASS)** | the cue-set strip now uses the per-letter palette (`HOTCUE8_GRID.md` §16) |
| 4 | A-C lose colour and need a load after D-H; side switch works | **colour loss fixed in the tree (emulator PASS)** | the deck's own page return was letting `p1_save` overwrite the A-C copy; one load is still unavoidable when the engine no longer holds that cue |
| 5 | LINK: sync off, no audio, EMERGENCY LOOP, stems leak to deck 2 | **gate added; LINK read path unproven** | adoption is scoped to the task that adopted; whether the peer's read runs in that task is unresolved (`docs/TASK_TABLE.md`) |

Items 1-2 need no code. Items 3-4 are fixed in the tree and passed their
emulator gates (not yet on a deck). Item 5 has a gate in the tree, but its
premise is only half-proven: the LINK server *tasks* are different from the
player's, yet the peer's read may be executed by the shared read manager
(see below and `docs/TASK_TABLE.md`).

---

## 1. TOUCH FX: "NOT INSTALLED" and a blank section

The panel's status line comes from `tfx_engine` and the DSP no-op site
(`tools/touchfx/tfx.c`: `!tfx_engine || R16(NOPSITE) != 0x0009` ->
`FX ENGINE NOT INSTALLED`). The ENGINE and the SCREEN are two different
installer steps (`keyshift_hot_apply.py --engine fx`, then
`touchfx_apply.py --engine-ok`). A blank tab means the screen step did not
run; "NOT INSTALLED" on every effect means the engine flag is 0.

This is the failure already seen on 2026-11-22 with another cable tester. On
that day `deck_session.py` printed one line and carried on, so the install
"finished" with an empty tab. Since then it prints a `WARNING: TOUCH FX NOT
INSTALLED` block and says the tab will stay empty. A 1.2 app built before that
change still only prints the old single line.

Two causes, both decided by the install log:

* the screen survey refused (`SURVEY OK` missing) -> memory in use, nothing
  written, tab blank; or
* the DSP engine step failed/probe refused -> `tfx_engine` stays 0.

TOUCH FX and Live Key Shift share the one proven DSP slot, so whichever is
installed last wins. If he ticked both, that alone can produce this.

**Ask for:** the install log (Activity > Details) and the exact tick boxes.
**Action:** power-cycle, install with *only* TOUCH FX ticked, then check the
tab. No code change.

## 2. STEMS: 6-7 s, then "lagging again or stops activating"

6-7 s is the `clean` build working as designed: mute is bounded by the 4.5 s
read-ahead plus the rewrite of what is already buffered. It is not the 1.3
`media` build.

The new information is that after a few uses it degrades. Three candidates,
in order of likelihood:

1. **A second reader takes over the file handle** -- see section 5. If
   anything else reads the same STEMS file (the LINK server, a preview scan),
   `current_file()` can `probe()` that handle and make it `cur_fp`. The local
   player's reads then count as `sm_foreign` and pass through unmixed: the
   mute stops working, or applies to the wrong stream. This also produces
   "sometimes instant, sometimes not" on a single deck.
2. **The rewrite window lags behind.** Each mask change rewrites the newest
   `REMIX_MAX` (8 MiB) of the read-ahead, on the media task. A second tap
   while the first rewrite is still running replaces `last_mask` and starts a
   new pass over a window that has moved; several quick taps can leave work
   queued and playback waiting.
3. **The window restarts after a jump/loop.** `win_extend()` only extends a
   contiguous window; after a jump the new window starts small, so the mute
   is partial until the reads catch up.

**Ask for:** `tools/stems_probe.py` output immediately after (a) a normal
6-7 s tap, (b) a tap that did nothing, and (c) the same after a hot cue jump.
The counters that decide it: `calls`, `hits`, `files`, `valid`, `remix`,
`remixb`, `foreign`/`switch` (read by symbol address), `thr*`, `lvl*`.
Also: does it happen with a non-STEMS track playing? (It should not.)

## 3. Cue D-H colours on the pads

The pads used the stock green "cue set" strip and orange held rim by design
(`HOTCUE8_GRID.md` §4 item 5). The overview markers *are* coloured (he
confirms all eight colours on the bar), which is the 1.1.2 feature working.

**Fixed 2026-11-24 in `tools/hotcue8/hc.c`:** the cue-set strip is painted in
the same per-letter colour as the markers (A green, B red, C blue, D orange,
E cyan, F pink, G yellow, H lavender), so a pad and its bar marker agree. The
module still fits its home: `_end` 0x09791FC8, 56 B under the light-mode
boundary 0x09792000. Emulator check PASS on pages 2/3
(`scratchpad/hc_colour_check.py`, screenshot
`screenshots/hotcue8/padcolour_check.png`). Not yet on a deck. The UTILITY
HOT CUE COLORS setting still governs the overview markers only.

## 4. A-C lose colour and need a load after D-H; the side switch

The first-press delay itself is known (`HOTCUE8_GRID.md` §15): a pad whose
cache does not hold its cue is state 3, so the first press loads it and the
player sits on the cue for ~0.33 s. 1.2's "keep a cached cue" fix removes the
pause when the engine still holds that cue, but a cue used on another page has
been evicted and costs one load.

What is new is the combination: "once D-H have been used, A-B-C are no longer
coloured, and they need a load again", and "I can switch ABC/DEF with the side
switch". The side switch changes the deck's page byte behind our back:

* `load_page(0)` is what calls `p1_restore()` and puts the deck's own A-C
  slots and pad-model records back. It runs from `hc_toggle`, `hc_next` and
  `hc_prev_page`.
* A page change made by the deck's own control does not run it. The live
  slots/pad models still carry the D-F page, so the A-C pads show the wrong
  colour/state and their engine cache no longer matches -> one load each.
* The bar markers for A-C read the `hc_p1s` copy when `hc_p1ok` is set; if
  page 1 was never re-entered through `load_page(0)`, that copy can be stale,
  which is consistent with "no longer coloured".

**Fixed 2026-11-24 (emulator PASS, not yet on a deck):** `p1_save()` now runs
only when the page the pads really showed (`hc_pagewas`) was already page 1.
The deck's own switch restores the page-1 slots itself; the old code saved
whatever was live on the first flush back, which was still D-F, so the saved
A-C copy (used for the pad letters and the bar markers) became D-F and the
colours vanished. The fix is one condition at the `p1_save` site -- no new
state, so the module stays inside its 2 KB home. `hc_pagewas` became a `u8`.

The one load that remains is inherent: if the engine no longer caches that
cue, the first press must load it (`HOTCUE8_GRID.md` §15). The fix removes
the wrong colour and the unnecessary reloads, not that first load.

**Ask for:** which control exactly (name/photo), and whether switching back
with the on-screen tab instead of the side switch also loses the colour.

## 5. LINK: the serious finding

His setup: one USB stick in the modded deck; the other deck loads and plays
the same track from it over Pro DJ LINK. Symptoms: a few ms of sync error
(modded deck "runs faster"), no audio from the second deck on the same track,
EMERGENCY LOOP on the unmodded deck twice, and once the STEMS mask appeared on
the second deck with only VOCAL left on.

There is already a known LINK hazard in this repo: on 2026-10-25 the modded
deck froze twice and the peer went to emergency loop while the peer played a
track from the modded deck's stick; the suspect was mods reading the ANLZ
context that the link server reuses, and guards were added to `pm.c`,
`rgb_detail.py`, `cw.c` and `hc.c` (`ROADMAP.md`, 2026-10-25 entry). That
explains a freeze/emergency loop on its own. It does **not** explain stems
appearing on the other deck.

### The stems hook adopts the LINK reader

`sm_fread` is installed at the media server's read (`HOOK 0x08D5FFA8`, plus
the direct slot `0x08DDFFD4`). The logic that mattered, before this fix
(abridged; the adopt branch also sets `armed = 0`):

```c
static int current_file(u32 fp)
{
    ...
    if (fp == cur_fp) return 1;
    if (!armed) { sm_foreign++; return 0; }
    if (fp != cand_fp) { cand_fp = fp; cand_n = 0; cand_st = is_stems(fp); }
    if (cand_st || ++cand_n >= 8) { probe(fp); armed = 0; return 1; }
    return 0;
}
```

`probe()` sets `cur_fp`, `valid`, `d_off`, `d_len`, and resets the single
global read window (`wpos0/wpos1/wbuf0`). `armed` is set on a track change and
**is cleared once a handle is adopted** (an earlier draft of this report said
otherwise): after that, reads of any other handle pass straight through. The
remaining hole was the track-change window itself: a load sets `armed` again,
and the next handle to read a STEMS file became the player -- including the
LINK server's handle if it read first.

That matters here because Pro DJ LINK serves the file over Ethernet through
the same media read path. When the second deck streams the same STEMS file
from this deck's stick, the hook can adopt the *server's* handle:

* the peer's bytes are mixed with **this deck's** `PMASK` -> stems on the
  unmodded deck, exactly the "only VOCAL" observation;
* the local player's handle now fails `fp == cur_fp` and becomes
  `sm_foreign` -> the local mute degrades or stops after "a few uses";
* both streams share one `cur_fp`, one window and one `throttle()`/`remix()`
  state -> interleaved positions, reads held by the short read-ahead, and a
  stream that can starve. That is a credible route to "no audio on deck 2",
  the peer's EMERGENCY LOOP, and a sync error as its buffer stumbles.

It also explains why the peer's symptom disappeared when he power-cycled or
used a non-STEMS file.

This logic is shared by every stems build (`stock`, `clean`, `instant`,
`media`): it is not a `media`-build problem.

### The gate: scope adoption by the reader's task (implemented; LINK effect unproven)

The tasker's switch routine (`0x08DFCEC2`) indexes its table with a byte at
`0x0B0E5D5C` -- the id of the task it is switching to, i.e. the running task.
The emulator answers the question this report left open: **the deck's audio
reader is task 90** at every media read (22/22 reads across Play and CUE),
while the idle task is 65. A reader in another task therefore carries a
different id.

`current_file()` now records the audio task at the first adoption and, before
adopting any later handle, refuses it when `R8(0x0B0E5D5C)` is not that task
(counter `sm_taskrej`). No task number is hardcoded: the module learns the
player's id from its own first read, so it does not depend on 90 being right
on another firmware -- only on the LINK server running in a different task.

* a LINK-server read of the same STEMS file is passed through untouched ->
  the peer gets the stock file, not this deck's mask;
* the adopt-once rule keeps the player's `cur_fp`, window and throttle state
  to itself -> the local mute does not degrade after a track change;
* the player's own reads (`fp == cur_fp`) are **not** gated, so a wrong task
  guess cannot silence the mute.

Task-table evidence (decoded from the ROM descriptors, `docs/TASK_TABLE.md`):
the firmware carries an NFS server (**NFSD 22**, MNTD 23, PMAP 24,
NFS_FCLOSE 25) -- a plausible but **unproven** file service for the peer --
plus the LINK protocol (**lnkmain 94 / lnkfrm 93 / lnktimer 92**), audio
streaming (**Streamd 89**) and the network wrappers (**84-86**). All are
different from the player's **RdMngExeUSB_TASK 90**; that the peer's read
executes in one of them is the open question.

**But the hook's task is not settled.** The NFS server also calls the
read-manager API (`0x08D620F8` -> `0x08D62580`, a request block in
`RdMngRcv_TASK`'s code) and stock `fread` directly (`0x08D2CEB8`) -- if
content reads are queued there, they execute in **90**, and the gate does
nothing. A deck session must log the task id at the hook during a LINK play
before this item is called fixed.

Two emulator gates:

* `scratchpad/stems_task_test.py`, PASS: a read from task 22 (NFSD) before
  any adoption is refused (`srvrej` 1, `switch` 0); the player's load then
  adopts (`switch` 1, `taskrej` 0); after a track-change re-arm, ten reads
  from task 65 are refused (`switch` stays 1, `taskrej` +10, bytes still
  returned).
* `scratchpad/stems_load_check.py`, PASS: a real STEMS track loaded through
  the normal USB path adopts once (`switch` 1, `valid` 1, `files` 1), the
  mixer runs (91 hits, 9408-byte deck reads), and `taskrej` stays 0 -- the
  gate does not get in the player's way.

Residual: the very first adoption is now guarded against the **known** LINK
task ids (`srvrej`), but not against a firmware whose ids differ, and not if
the peer's read runs in task 90. The opt-in preview latch is **off**: the
emulator's first track load kept the preview at zero and all 699 reads were
blocked. The emulator also never calls the direct read slot (`0x08DDFFD4`: 0
calls while the media slot ran 15), so the deck must confirm the first
adoption there still records task 90.

### What settles it (read-only, one deck session)

With the peer playing the same STEMS track from this deck's stick:

* **First, settle the reader.** The probe build logs the last 32
  non-`cur_fp` reads as `(task, fp, pos, n, why)`; run
  `tools/stems_probe.py` while the peer plays. Full steps and the decision
  table: `docs/LINK_TASK_PROBE.md`. If the peer's reads log **90**, the task
gate cannot work and the fix has to move to handle provenance (the read
request's client field). If they log 22/89/92-94, the gate is right.
* `tools/stems_probe.py` now prints `switch`, `foreign`, `taskrej`. While the
  peer streams, `taskrej` must climb, `switch` must stay put, and `hits` must
  keep climbing for the local player. If `switch` climbs instead, the LINK
  read arrived *before* the player's first adoption -- the residual above.
* with the same LINK setup but stems not installed (or a non-STEMS file),
  repeat: no audio / emergency loop should not happen. If it still does, the
  ANLZ guards are the remaining suspect and this section is only half the
  story.

### What to tell users meanwhile

Using a second USB stick in the peer deck avoids the shared-reader path. With
one stick and LINK, stems is not safe in 1.2: power-cycle if a peer will play
from this deck.

---

## Reply to the tester (draft)

Thanks, this is a very useful round.

* **Touch FX / blank section:** that is an install failure, not something the
  deck can fix by tapping. They are two separate install steps: the effects
  line reads "NOT INSTALLED" when the audio-chip engine was not installed,
  and the empty tab means the screen step was skipped. The log names which. Please power-cycle, install again with *only* TOUCH FX
  ticked (not Key Shift -- they share one slot), and send the Activity >
  Details log if it still comes back blank.
* **STEMS 6-7 s:** that is 1.2's normal speed (about 5 s plus the rewrite), so
  it is working as shipped. The "stops after a few uses" part is new and I
  want the probe output: run `tools/stems_probe.py` right after one normal
  tap, one that did nothing, and one after a hot-cue jump. Also tell me if it
  happens on a non-STEMS track.
* **Pad colours:** fixed in the build I am testing. The pads now use the same
  per-letter colours as the bar markers (A green, B red, C blue, D orange,
  E cyan, F pink, G yellow, H lavender), instead of all green/orange. It
  needs one deck check before it ships.
* **A-C after D-H / side switch:** also fixed in that build. The side switch
  was making the module save the D-F page over its copy of A-C, which is why
  the colours vanished. The first press on a cue the deck no longer has
  loaded will still take the short load once; that part is the deck's own
  engine and is separate. Which control is it exactly (a photo is fine), so
  I can test the same one?
* **LINK:** this is the important one, and thank you for testing two decks.
  The cause looked like the stems code hooking the deck's shared file reader
  and mistaking the *other* deck's LINK stream for its own player. The build
  now refuses reads from the known LINK tasks before the player is seen, and
  from any other task afterwards. I am not sure yet that is enough: the deck's
  file service can route reads through a shared worker. Please retest the
  same two-deck, one-stick setup and send the `tools/stems_probe.py` output
  (it now prints the last 32 foreign reads with their task id). That tells me
  which case we are in. Until then, a second USB stick in the other deck is
  still the safe workaround.
