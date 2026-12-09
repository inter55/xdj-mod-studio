# 8 hot cues at once on the PERFORM screen (design + emulator prototype)

Status 2026-11-07: **integrated** into the real module (`tools/hotcue8/hc.c`
plus `hchook.S`): one cave, one flush hook, one touch hook, the view toggle in
entry-table slot +12, and every installer (deck flash, the app's emulator, the
baked firmware image) chains the touch pool. Gate: `tools/hotcue8_test.py`.
**Never run on the deck.**

Changes from the prototype below (decided during integration):
- **Tap** the HOT CUE tab toggles the 8-pad view; **swipe** still pages A-C /
  D-F / G-H, so the deck-side "set D-H on the deck" path (which needs pages
  2/3) keeps working. A swipe leaves the 8-pad view. Both views sit on page 1.
- `hc_armed` guards the view: if the touch hook is not installed (an older
  install, or a baked image built before this), a tap keeps its old meaning
  and pages instead of drawing pads whose presses would reach the stock zones.
- Empty pads are still **swallowed** in the 8-pad view rather than setting a
  cue: setting lives on pages 2/3, where REC is already blocked.
- The prototype's separate `0x09850000` cave and its own glyph copy are gone;
  the pads share `hc_glyphs.h` and the hot-cue state already in the module.

Files:
- `tools/hotcue8grid/hg.c`, `hghook.S`, `build.sh` — the C module (3.6 KB,
  0 FPU instructions, built with sh-elf-gcc, so the compiler places the
  delay slots).
- `tools/hotcue8grid_test.py [SNAPSHOT]` — emulator test (defaults to
  `$TMPDIR/hotcue8_loaded.pkl`).
- `screenshots/hotcue8grid/` — `row.png` (the full screen), `held_E.png`,
  `empty_GH.png`, `overview.png`.

Snapshot used: `tools/hotcue8_emu.py` mini stick (track with hot cues A-H at
5, 13 … 61 s, the user's library left untouched) + one PERFORM tap. Every
press scenario reloads it, because a stock hot-cue press stalls the emulated
panel link (CLAUDE.md §48).

## 1. What the stock firmware does (found today, emulator + disassembly)

The A/B/C pads are touch zones 23/24/25 in the zone table 0x080D5D38
(x 116/231/345, y 232, 99×63). Their handlers do one thing: set a panel KEY
bit.

| pad | zone handler | key bit |
|---|---|---|
| A | 0x08DD0BA4 | KEY+86 (0x0B6C7A7E) bit 0x40 |
| B | 0x08DD0BB4 | KEY+86 bit 0x80 |
| C | 0x08DD0BC4 | KEY+87 (0x0B6C7A7F) bit 0x01 |
| REC | 0x08DD0BD4 | KEY+86 bit 0x20 (also re-checks the finger is still inside) |
| CALL | 0x08DD0C18 | — |

(r6 = 0x0B6C7A28 at handler entry was confirmed by trace.) The handler runs
on every panel frame while the finger is down. The snapshotter 0x8D4A7A2
copies the key bitmap into 0x0B6C40B8. The hot-cue **consumer** at
0x8D44200.. compares snapshot bytes 34/35 with the previous frame (rising
edge) and tail-jumps into the **hot-cue handler 0x8D391E6** with
`r4 = slot index 1..3`. That handler reads the slot's press state from
0x8D38F8E (tables 0x0B6C3C64 / 0x0B6C3C74 + 4·n, plus 0x0B6C42EC). Those
tables hold the hot-cue press/play state machine (0 = idle, 1/2 = active,
5/6 = transitions; written by 0x8D3858C..0x8D38680), not "is the cue set".

This is the same mechanism the beat-jump pads use: hold a panel key bit
while the finger is down. That mechanism is already proven on the real deck.

## 2. The design

**Layout.** In HOT CUE mode with the 8-pad view on, the stock row
`A B C REC CALL` (y 232..295) is replaced by eight pads A-H. Each pad is
58 px wide with a 5 px gap (63 px apart), from x 116 to x 615. They use the
stock pad colours, a green top strip when the cue is set, and white
Helvetica Neue letters (the existing `hc_glyphs.h`). Empty pads are drawn
dark with grey letters. The held pad gets an orange rim.

**Which slot is borrowed.** Pad n uses live slot `k = (n-1) % 3`.
- A, B, C use their own slots. Nothing is written; only the key bit is held.
- D-H borrow a slot: D→0, E→1, F→2, G→0, H→1. This is the same slot that
  the existing pager (`tools/hotcue8/hc.c load_page`) would use for that cue.
  When the finger goes down, the slot's 64 bytes are saved and cue n is
  written in using hc.c's field layout (state 6, number, ms, loop, 1/150 s).

**How the press reaches the stock handler.** The module chains in front of
the touch hook (pool 0x08D5278C, in front of `perform_pads`' ptouch). On a
new press (stock hit-tester idle, ZSTATE 0x1E; pads latch free) on a set
pad, it takes the press:
- It sets the slot-k key bit on every down frame.
- It never calls the stock hit-tester for that press, so no zone handler
  runs and REC can't be hit by accident.
- On release it clears the bit. Then, 8 display flushes later, it writes the
  saved slot bytes back, so slot k holds its own cue (A/B/C) again.

The stock consumer and handler 0x8D391E6 then run unchanged. A new track
(preview hash change) drops any pending restore, because the firmware has
reloaded the slots itself.

**REC / CALL / delete.**
- REC and CALL are not on the 8-pad row. They stay reachable by switching
  the 8-pad view off (stock row). So REC mode is never entered from this
  view. Pressing a set pad in REC mode would overwrite that slot, which
  would save cue D-H as A-C on the stick.
- Empty pads and the gaps between pads are swallowed. They latch until
  release, so sliding the finger onto a set pad does not fire it. An empty
  stock pad press could record a cue into the borrowed slot.
- **Delete: cannot combine with a pad -- settled 2026-11-07 (emulator).**
  MEMORY-DELETE is **zone 17 (0x11)**, rect x 715 y 232 67x53, handler
  `0x08DD0B60`; tapping it sets **KEYB+84 bit 0x40** and nothing else that a
  pad reads (QUANTIZE next door still shows its documented KEYB+91 0x80).
  That bit is set by DELETE's own *zone handler*, not by a panel key -- holding
  the `"Delete"` frame bit leaves it at 0. And a panel frame carries **one
  touch point** (payload +22..+25: one X, one Y), so DELETE and a hot-cue pad
  cannot be pressed at the same time, on the emulator or on the deck. The
  "delete a borrowed slot" combination does not exist.
  `hc_touch` still reads the bit and swallows D-H presses while it is set, as
  defence in depth; that guard deliberately cannot be driven through the
  single-touch panel, so it is not claimed as emulator-tested. A-C presses are
  never blocked: DELETE + A deletes cue A, which is what the screen shows.

**Toggling the view.** In the prototype this is just a byte (`hg_view`,
entry +8 `hg_set_view`). For integration, the proposal is that the HOT CUE
tab swipe, which pages A-C/D-F/G-H today, switches between the "8 pads"
view and the "stock row with REC/CALL" view. The 8-pad view replaces
paging, so `HCPAGE` stays 0 and the hc.c letter overlay goes away. The
module already only acts when HCPAGE == 0, PMODE == 0 (HOT CUE), MODS ON
and MODEW == 7.

## 3. What the emulator proved (tools/hotcue8grid_test.py)

- 8 pads drawn on the PERFORM screen. Gaps and empty pads are swallowed,
  and a finger sliding from an empty pad onto a set one does not fire it.
- Pad E held: slot 1 = cue E (5, 37000 ms), KEY+86/0x80 up, stock
  hit-tester untouched, slots 0/2 untouched. On release the bit drops and
  slot 1 is restored byte-exact (cue B).
- Pad A: no slot write. Pad H, sitting where stock REC was: slot 1 = H, and
  the REC zone is never latched.
- View off: the stock A zone is reached as before.
- **Handler entry (py core trace):** 0x8D391E6 is entered with r4 = 2 and the
  slot holding cue 5 (pad E), r4 = 2 / cue 8 (H), r4 = 3 / cue 6 (F),
  r4 = 1 / cue 1 (A). That is the same entry a stock B press makes
  (r4 = 2 / cue 2), and no zone handler runs for our pads.
- The delay-slot scan of the build (no branch or PC-relative load in any
  slot, §119) is clean. A literal-pool word that decodes as `bra` is
  filtered out by its out-of-module target.

**Not proven (emulator limits):** the actual jump or audio. In this lineage
the handler's state check 0x8D38F8E returns 0 for the stock press too
(tables 0x0B6C3C64/74 are all zero; stand-in DSP), so neither stock nor ours
gets past the gate. The deck is the judge.

## 4. Deck questions / risks before any install

1. **Restore timing.** On a stopped deck, holding a hot cue plays from it
   and release returns to the cue. If the engine reads the slot **at
   release** or later, the 8-flush holdoff (~130 ms) must cover it. Check:
   hold E while stopped, release, and confirm it returns to E, not B.
2. **Delete/SHIFT key bits** (see above). Settle this before the first deck
   run.
3. **Track unload / save while borrowed.** If the deck writes hot cues back
   to the stick on unload (it does for recorded cues), a borrowed slot
   could be saved. The borrow window is only the press + holdoff. The track
   hash drops a stale restore. Recommendation: also refuse a D-H press while
   the deck is in a load/eject transition (mode word check).
4. **Cave address.** HG_BASE defaults to 0x09850000 (emulator only: the old
   VF base, believed free). The deck rule applies: survey it read-only in
   idle/loaded/playing before installing (§75/§77). Better: merge into the
   hotcue8 module at 0x09790000 during integration.
5. **Pad colours.** No per-cue colours yet (rekordbox colours live in
   PCO2/PCP2; the stock 700 row doesn't show them either).

## 5. Integration (done 2026-11-07)

- Touch logic moved into the hotcue8 module (one cave, one flush hook, one
  touch hook). `load_page`, `find_cue` and the page letters all stayed: paging
  is what lets D-H be set on the deck, so it was not retired.
- In perform_pads the HOT CUE tab **tap** now calls `hc_toggle` (entry +12);
  the swipe keeps calling `hc_next` / `hc_prev_page`. `phhc`'s REC block is
  unchanged and still guards pages 2/3.
- Installer order: code + zeroed bss, both chain words (`hc_prev`,
  `hc_tprev`) written from the live pools, then LW: armed flag, touch pool,
  flush pool last (a failing step unwinds what it already did). Revert unwinds
  touch before flush. The touch pool chains in FRONT of perform_pads' ptouch.
- Baked firmware: `permanent_build.bake_hotcue8` writes the same three words,
  so a permanent build has the view too.
- Gate: `tools/hotcue8_test.py` (8-pad view legs + the paging legs) and
  `tools/perform_pads.py emu`. `tools/hotcue8grid_test.py` is kept as the
  prototype's own record; it still builds the standalone unit.

## 6. 2026-11-08: the paged pads played A-C (wrong cue store)

Deck report: pages 2/3 showed D-H, but D played A, E played B, and so on;
the D+ pads showed a half-drawn loop icon and the waveform still had A-C.

Measurements (`build/hc_page_probe.py`, stock snapshot with cues A-H):

- A page rewrite of the three live player slots (0x0B6C4118) is **kept**:
  after a swipe the slots read state 6 / number 4-6 / D-F's ms, and they
  are still there 30M steps later. The deck does not revert them.
- The deck keeps every pad's cue **twice more**, in two 8-record models of
  its own, 0x38 bytes per record at `0x0BA28800` and `0x0BA2A52C`:
  `+0x00 u16 state (6)`, `+0x02 u16 number`, `+0x04 ms`, `+0x08 loop`,
  `+0x0C 1/150 s`. Both models held A/B/C through the whole run and never
  followed the slots.
- Cue times 29 s / 37 s / 45 s / 53 s / 61 s (D-H) appear **nowhere** in
  RAM after a stock load: only A-C are ever loaded, into the ctx entries,
  the slots and the two models.

So the pager was writing the one copy playback does not read. `load_page`
(and the 8-pad borrow) now write the two model records as well, and the
borrow path saves/restores them byte-exact. The gate asserts both models
follow page 2 and go back to A-C on page 1.

Also fixed in the same change: `letter()` repaints the whole pad face
instead of a 26x22 box, which had left the stock letter and loop badge
half visible on the paged pads.

**Still deck-only:** whether the recall reads the models or the ANLZ
entries. If D-H still play A-C after this, the next step is to hook the
press path (0x8D39940) and feed it the paged cue's ms.

## 7. 2026-11-08 second pass: what else a model record holds

`build/hc_model_probe.py` dumps all 8 records of both models byte by byte
on a stock load and again after a page. Measured:

- A record uses **only +0x00..+0x0D**; the tail +0x10..+0x37 is zero on
  every stock record, set or empty, so `model_set` need not touch it.
- A set record: state 6, number, ms, loop (-1 = no loop), pos =
  ms*3/20 truncated (5000 -> 0x2EE, 29000 -> 0x10FE), exactly what hc.c
  writes.
- An **empty** record is state 0 / number 0 / ms 0 / pos 0, but the loop
  differs per model: `0xFFFFFFFF` in `0x0BA28800`, `0` in `0x0BA2A52C`.
  `model_set` now takes the empty loop as a per-model argument instead of
  writing -1 into both.

Two logic defects found in the same pass and fixed:

1. `scan_pads` (setting a cue from an empty pad on page 2/3) wrote only the
   live slot, so a deck-set cue would draw but not recall until the page
   was reloaded. It writes both model records now; `hotcue8_set_test.py`
   asserts the models hold the new cue and still hold it after paging.
2. `hc_toggle` / `hc_next` / `hc_prev_page` restored a borrow only when
   `hc_restore` was pending, but a press that is still held has
   `hc_borrow` set with the countdown at 0 -- the borrowed bytes would then
   be left in the slot. All three check `hc_borrow` now (defensive: the
   single touch point makes the sequence hard to drive).

The standalone prototype `tools/hotcue8grid/hg.c` had the same
slot-only borrow and now writes/restores the model records too;
`tools/hotcue8grid_test.py` is runnable again (it defaults to the hotcue8
snapshot and opens PERFORM itself).

## 8. 2026-11-11: hardware (1.0.9, cable) -- D-H show but recall A-C

Deck report (Reddit, over the USB cable): stems work after ~30 s, the 8-pad
view shows all eight cues and D-H can be set, but pressing D/E/F/G/H plays
A/B/C. Unaffected by the HOT CUE GATE setting, which is expected: that
gate only arms the pause latch in the touch hook (`pgate`), never recall.
The mapping is per slot index (`k = (n-1) % 3`: D->A, E->B, F->C, G->A,
H->B), which is the pager's own borrow rule.

Firmware evidence (the user's own 1.15 image, `blk1.bin`, little-endian):

- `0x0BA28800` (MODEL_A) is referenced by **no instruction** in the whole
  image (0 literal refs); `0x0BA2A52C` (MODEL_B) has one. Writing the
  models can only affect what is drawn.
- The press path `0x8D39940..0x8D39C10` reads neither the live slots
  `0x0B6C4118`, nor the models, nor the ANLZ ctx pointer `0x09826BE4`.
  It works from `0x0B6C41E4`, the press-state tables `0x0B6C3C64/68/84`,
  and calls `0x8D379AC`, `0x8CFB37E`, `0x8D3BA02`, `0x8D4B0BC`,
  `0x8D2F402`, `0x8D2F9DE`.
- The slots are loaded by the gate function `0x8D38F8E` (its literal pool
  at `0x8D38EC0` holds `0x0B6C4118`), i.e. they answer "is this pad set?",
  not "where is this pad".

So the borrow writes the one copy recall does not consult: the position is
resolved by pad index from a store still unidentified. This closes the
question left open in section 6 ("whether the recall reads the models or
the ANLZ entries"): it reads neither.

Attempts and what they rule out:

- `tools/hotcue8_recall_probe.py` (new): boots the **with-mods** image in
  QEMU, loads the 8-cue mini stick, opens the 8-pad view and presses every
  pad, reading `0x0B6C0F10 + 0x14*k`. Measured twice:
  - playing, the words simply follow the track (764, 764, 766 -> 1214 ->
    1666 -> 2116, about 2 s per two pads), and pads B/C stay on A's value
    instead of moving to 1950/3150: they are playhead mirrors;
  - parked, the deck did not stay parked ("parked at 736 (playing: False)"
    then 736 -> 1186 -> 1636 -> 2090) and **no press produced a cue value
    at all** -- pad A read 736 (4.91 s), i.e. where the playhead was, not
    cue A's 750.
  So in the emulator's 8-pad view the press does not reach a seek; this is
  the same wall as the gate `0x8D38F8E` returning 0 for stock presses.
  **Recall cannot be verified in the emulator** through these words; the
  "CALL writes 0x2EE" seen by `hotcue_call_diff.py` was the same field read
  once with the deck at rest.
- The earlier `hcq_*.log` runs compared POS150 while the track played, so
  every pad looked WRONG regardless of what it did.

Next step (unchanged in direction, now with the right place to look): hook
the press path at `0x8D39940` and substitute the cue time the deck is about
to use, instead of hoping a borrowed slot is read. Because the emulator
does not perform the seek at all, the only honest verification is a build
tested on the deck over the cable -- one track, pads D-H, watch which cue
plays.

## 9. 2026-11-11: the press path itself, and the fix

Disassembly of `0x8D39940..0x8D39A40` (little-endian, `--adjust-vma=0x08000000`)
quotes the mechanism exactly:

    8d39974  r6 = @(28,r2)      r2 = 0x0B6C41E4 -> the pad number (+0x1C)
    8d39978  cmp/eq #23,r0      bf -> not our zone
    8d3997c  r2 = r14<<2 ; r6 = 0x0B6C3C84 + r2      per-pad table entry
    8d399ee  r2 = @r6 ; tst ; bt 0x8D39C02            empty -> no jump
    8d399f8  r5 = 0x0BA14AE8 + r14*16                 per-pad 16-byte record
    8d399fe  jsr 0x8CFB37E                            (0x0B6C41E4, record-12)
    8d39a1c  r2 = @(r1-4)  cmp/eq @(44,0x0B6C41E4)    compare 1
    8d39a2e  r2 = @(r1-16) cmp/eq @(12,0x0B6C41E4)    compare 2
    8d39a3c  jsr 0x8D3BA02 ... (then 0x8D4B0BC, 0x8D2F402, 0x8D2F9DE, 0x8D38F34)

The jump point is taken from a **per-pad record the deck keeps for that pad**
(the 16-byte record at `0x0BA14AD8 + 16*i`, plus the audio chip's copy), not
from the live slot's `+0x0C` ms. That is why the borrow could never work: a
borrowed slot changes what the pad *shows*, while the press jumps to the point
remembered for that pad, which for a never-used pad is A-C's.

So the fix, in `hc.c`, stops *clearing* that record for a D-H press and **arms
it with the pad's own cue** (`pad_arm`: `{0, 0x40, ms*3/20, loop or -1}`),
both in the 8-pad borrow (`hc_touch`) and in setting a cue from an empty pad
(`scan_pads`). The stock press path then jumps to the number the pad carries,
whatever it believes the slot holds.

Ordering: the handler reads that record at the key edge, inside the same
flush as the touch hook, so `hc_hook` re-arms it on **every** flush while a
D-H pad is held (`hc_hold_ms` / `hc_hold_loop`). That covers the window where
the borrow is still up but the slot has been put back.

Gate: `tools/hotcue8_recall_test.py` (new) checks the record instead of a jump,
so recall is covered without the seek the emulator does not perform. Measured
on the shipped `hc.bin`: every D-H press arms `{0, 0x40, n*3/20, -1}` -- D
4350, E 5550, F 6750, G 7950, H 9150 (29..61 s) -- it is still armed several
flushes later, release returns the empty pattern `{0, 0, -1, -1}`, and a press
on A/B/C leaves the record untouched. PASS.

Status: builds, and the emulator gates (`tools/hotcue8_test.py`,
`tools/hotcue8_set_test.py`) must still pass, but **recall itself is
unverified** -- the emulator performs no seek at all (§8), so only a deck run
can confirm it. Nothing was installed on the deck for this.

## 10. 2026-11-12: the real cause -- the slot's cue number is an index

Report on 1.0.9 (Italian tester, cable install): "D-H are shown, but D, E,
F, G, H always play A, B, C, with Gate Cue on or off".

§9's `pad_arm` did NOT fix it: in QEMU (real audio chip, `CALL=1 HOLD=2
QOFF=1 tools/hotcue8_qemu_test.py`) page-2 pads still played A/B. Its build
also ended at 0x09792038, inside the light-mode module (0x09792000) -- never
install that build. It is removed, and `hotcue8_recall_test.py` is retired.

What the emulator actually shows (our emulator, real audio-chip program,
CALL first -- stock pads do nothing before CALL, which is why earlier runs
"saw no seek"):

1. **The cue number is an index.** The slot's +0x0A number goes into the
   deck's 3-pad tables. With 4..8 there a press jumps to the cue and then
   playback STOPS: no more stick reads, the audio counter freezes, the pad
   sits in state 5 ("loading") forever. Same slot with number 1: jumps to
   D and plays on. Tested on the untouched 1.0.9 module too, so this is the
   shipped bug; on the deck it came out as "D-H play A-C".
2. **Pad state word.** 0x0B6C3C78 + 4*k: 3 = "cue set, load it", 5 =
   loading, 1 = loaded (pre-loaded for an instant start); 0x0B6C3C68 + 4*k
   = triggered flag. A pad used once stays 1 and keeps playing its old
   point; the press routine 0x8D3974A (state 4 -> 6, else -> 5 and request a
   load) and the poll loop 0x8D38E80 reload a pad at 3. In the "pad A used,
   then page 2" case only this word decided the jump (5.31 s vs 29.00 s);
   the 16-byte records, the descriptor and the "current cue" copy at
   0x0B6C3C20 did not.

Fix (hc.c): every slot and pad model the module writes carries the PAD
number (k+1), the letter is the module's own business (PADNUM); whenever it
changes what a pad holds it sets the state word to 3 (0 if empty) and the
triggered flag to 0 (`pad_reload`). Module ends 0x09791FE8 (24 B left).

Proof:
- `tools/hotcue8_jump_emu.py` (new): page 1 A/B, A used then page 2 pad 1 =
  D, E, D again, back to page 1 A/B, 8-pad D/H/A: all 10 land within 0.3 s.
- `tools/hotcue8_qemu_test.py` CALL=1 HOLD=2 QOFF=1: PASS, playback goes on
  after every jump.
- hotcue8_test x3 fixtures, browse x2, set: PASS (expectations changed from
  "slot number = cue number" to "pad number + the cue's time").
Not tested: Gate Cue on (held-press only in tests), a real deck.

## 9. 2026-11-18: paging back to A-C ("the ABC cues disappear")

Deck report (LingonberryMurky5767, 1.1, installed over the cable): "switching
pages on the hot cues causes the ABC cues to disappear and when pressing the
hot cue button ABC again it pauses the track then goes to the cue point".

- **The cue data is not lost.** Emulator (8-cue rekordbox fixture): after a
  full A-C -> D-F -> G-H -> A-C round trip the three live slots and BOTH pad
  models hold A-C byte-exact (`hotcue8_test.py`), and the A-C row is
  pixel-identical to the row before paging when the stock firmware redraws it
  (`hotcue8_repaint_test.py`).
- **The visible fault was a repaint.** Pages 2/3 are painted by this module;
  page 1 was left entirely to the stock firmware. A deck that does not redraw
  the pad row by itself therefore kept the empty paged faces on screen after
  the page byte went back to 0 -- the pads look cue-less even though pressing
  one jumps to the right place.
- **Fix** (`tools/hotcue8/hc.c`, `hc_pagewas`): the flush hook remembers the
  page it last painted; on the first flush after coming back to page 1 it
  repaints the three stock pads once with the same routine pages 2/3 use
  (letters A/B/C, cue-set strip, pad texture), then leaves the row alone.
  New track, MODS OFF and the TOUCH FX panel behave as before.
- **Gate**: `tools/hotcue8_repaint_test.py` -- PERFORM, baseline row, page 2,
  page 3, page 1: row after the round trip is **0 px different** from the
  baseline, exactly one paint on the return, none on later frames, pads still
  A-C. PASS. Also re-ran hotcue8_test, hotcue8_browse_test, touchfx_hc_test
  and hcpad_test (hcpad_test needs the emulator clock build:
  `HP_CFLAGS="-DHOLD_MS=900u -DREC_GAP_MS=2400u" sh tools/hcpad/build.sh`;
  rebuild with the default flags before a deck install).
- **Second half of the report, answered by the tester**: "after paging back
  to ABC all three pads do the pause when pressed, than the next press it
  goes back to normal" -- so it is the first press of each pad, not every
  press.
- **Cause**: a pad at state 3 ("cue set, load it") makes the deck load the
  cue on the press, and that load re-cues the track -- the pause. Paging
  wrote 3 into all three pads. Nothing pre-loads them in the background: the
  poll loop 0x8D38E80 is gated on PADREQ/PADEVAL, and nothing sets those
  (writing them by hand re-cues the track, 2026-11-17).
- **Fix** (`p1_restore`): the pads keep their engine cue while we are away
  unless something pressed them, so an untouched pad does not need a reload
  at all. `p1_save` now also stores each pad's state word and triggered flag;
  `p1_restore` puts them back when the pad is untouched (word still 3, or 0
  when the other page's pad was empty) and only writes 3 (`pad_reload`) for a
  pad that was used -- that one really does hold another cue now. Only the
  settled values 0/1 are restored; anything transient takes the reload.
- **Gate**: `tools/hotcue8_repaint_test.py` now also checks the states: a
  round trip with no presses gives back `[0,0,0]` (the values it started
  with), a pad marked loaded on page 3 gives `[0,3,0]`, the row stays
  pixel-identical and the pads still hold A-C. PASS. `hotcue8_jump_emu` still
  lands all 10 jumps (the A press after the round trip reads 5.00 s, i.e. no
  load first); hotcue8_test and hotcue8_browse_test PASS.
- **Not deck-verified.** The reasoning is that the engine cue survives a page
  change, which the emulator cannot show (it never loads pads either way);
  the deck reading that would settle it is: page away, page back, press A on
  a track that was already playing -- no pause = the fix works.

## 10. 2026-11-18b REC on pages 2/3 is the deck's RECORD MODE (not a store)

Deck report: "when i click REC and swipe it creates a D cue without me even
clicking d". That was our own 2026-11-13 shortcut: a REC tap called
`hc_rec()`, which set the FIRST EMPTY pad of the page at the playhead.

- The XDJ-700 manual (Setting Hot Cue) says what REC actually is: touching
  [HOT CUE (REC)] switches the deck into the hot cue **recording mode** (the
  A/B/C pads light red), then you touch the pad at the point to record; touch
  REC again to leave. Nothing is recorded by the REC touch itself.
- **Fix 1** (`hc.c hc_rec`): REC arms/disarms the mode (`hc_recarm`) and
  writes nothing. A pad press while armed stores THAT pad at the playhead
  (`set_pad(..., force)`), over an existing cue as stock does. The store runs
  from the touch chain (`hc_rec(k)`), and `hp.c` swallows that press, so the
  pad does not recall anything in record mode -- stock does not either. The
  mode is cancelled by a page change, another screen/mode, MODS OFF, the
  TOUCH FX panel and a new track.
- **Fix 2** (`hcpad/hp.c`): a finger landing on REC is now only a REC tap if
  it lifts without sliding (`st == 5`). A slide that starts on REC pages
  (left = next, right = previous) and neither arms the mode nor stores a cue;
  one mode change per `REC_GAP_MS` (the panel reports a long press as quick
  lift/press bounces -- the 2026-11-16 "three cues" bug).
- **Pads light red while armed** (`hc.c letter()`): the strip and the letter
  of all three pads go red, the same colour change stock makes on A-C, so the
  mode is visible.
- **Fix 3, found by the gate** (`hc.c p1_restore`, `hc_p1used`): a pad used
  on page 2/3 leaves the deck's engine holding THAT page's cue while its
  state can read 1 ("loaded"), so returning to page 1 restored the saved
  state and the pad never reloaded -- A played D. `hp.c` now marks the pad
  used (it sees every press on the row), `scan_pads` marks it too, and
  `p1_restore` writes 3 (reload) for a used pad instead of restoring.
- **Gate**: `tools/hcpad_test.py` (emulator clock build
  `HP_CFLAGS="-DHOLD_MS=900u -DREC_GAP_MS=2400u" sh tools/hcpad/build.sh`) --
  REC tap leaves the cues untouched and arms; REC again disarms; armed pad 1
  stores D at the playhead with E/F untouched; a swipe starting on REC pages
  to G-H and stores nothing; three quick REC taps change the mode once;
  after all of that the return to A-C plays A at 5.00 s. RESULT: PASS.
  Also PASS: hotcue8_repaint_test, touchfx_hc_test. Not run:
  hotcue8_set_test (its fixture is missing from $TMPDIR).
- **Not on a deck.** Deck check: PERFORM, page D-F, touch REC (pads go red,
  nothing stored), touch D (D set at the playhead), touch REC (red off);
  then swipe A-C -> D-F from anywhere on the row, including from REC, and
  confirm no cue appears.

## 11. 2026-11-20 deck result (1.1.1 build): paging / REC / D store PASS

Deck <deck serial>, fw 1.15, RAM-only install in the documented order
(pads -> hotcue8 -> hcpad, one shell open each, >=30 s apart; all three
`RESULT: PASS`, LW self-test OK, no read-back mismatch). Test on a playing
track, PERFORM > HOT CUE:

- page 2 shows **D E F** (swipe/tap on the tab pages, letters correct).
- REC tap: all three pads light **red**, letters stay D E F, **no cue is
  stored**. Awaiting the pad press is the record mode from the manual.
- armed pad 1 press: **D is stored at the playhead**, D plays it, E/F stay
  empty and page-1 A stays empty (nothing is written to the stick).
- counters read back after the test: `MSOFF 0, MODEW 7, hc_armed 1,
  HCPAGE 1, hc_pagewas 1, hc_draws 2559, hp_pages 1, hp_taps 1,
  hc_recs 1, hc_sets 1` -- the paging, REC and store paths all ran on the
  deck, not just in the emulator.

**Known cosmetic limit confirmed in the same test: the hot cue marker on
the WAVEFORM still reads A, not D.** The cue is stored in the deck's slot 1
(the `k = (n-1) % 3` borrow rule), and the waveform marker's label is the
firmware's own name for that slot; the deck's vocabulary is A/B/C only.
The only way to make the deck itself say D is 4..8 in the number word, which
§10 measured as "jumps, then playback stops". The pad row and playback are
correct; relabelling the marker needs a hook in the waveform marker painter
(new RE, cosmetic only) -- not in 1.1.1.

Not covered by this run: the LINK colour fallback (no second Pro DJ Link
player was available; recorded as untested) and a pad-colour comparison
against stock orange (the user reported red, the 2026-11-18 orange report
was not repeated).

## 12. 2026-11-20 follow-ups from the 1.1.1 deck look

Three deck reports on the shipped 1.1.1 build, in the order they came:

1. **"the DEF text is going red too, only the top bit should"** — record mode
   was recolouring the pad letters as well as the strip. `letter()` now keeps
   `fg = 0xFFFF`; only rows `PAD_Y+4..+7` go red. **In 1.1.1**, and seen
   working on the deck by the user ("it works").
2. **"shouldn't we have a symbol on the empty pad? ... blank one after H"** —
   the G-H page carries two cues, so its third pad was repainted and then
   skipped (`idx > 7` returned early), leaving a bare face. `letter()` now
   paints a short white dash there. **In 1.1.1**, seen on the deck.
3. **"no, like it sets it u just cant see it"** — the real answer to "it
   doesn't work until I click REC to close": the cue WAS being stored, but
   record mode painted all three strips red, so a pad that had just recorded
   looked empty until the mode was closed. Now only EMPTY pads go red; a pad
   that holds a cue keeps its green set strip, so the store is visible while
   the mode is still armed. **NOT on a deck and not in any release yet:** the
   deck dropped off USB before this build could be installed (the installer
   refused with `found 0 shell interface(s)`, and two waits of 80 s and 150 s
   never brought it back). Gate `hcpad_test` PASS (REC arm, pad store at the
   playhead with E/F untouched, swipe-from-REC pages and stores nothing,
   A-C restore) — emulator-passed only.

Still open from the same session: the **waveform marker says A** for a cue
recorded as D (the deck's own slot name; see §11), which needs a hook in the
waveform marker painter — queued as a later release, unstarted.

## 13. 2026-11-22: "has to load the cues again" / "D-H work with some initial delay"

Two 1.1.2 reports (stick-file user, cable tester) describe the same thing:
after paging, the first press on a pad is slow / pauses ("loads"), the second
press is normal.

Emulator (real audio chip, `$TMPDIR/hc_rb_s0_loaded.pkl`, scratch script
`hcpause.py` in the 11-22 session) -- pad state words `0x0B6C3C78+4k`:

    after CALL           [3,3,3]   (stock: "cue known, not loaded")
    press A              jumps, plays on, A -> 1 (loaded)
    page 2 (D-F)         [3,3,3]   (pad_reload: our cues need a load)
    press D              jumps late in the hold (= the load), D -> 1
    back on page 1       the pad used on page 2 -> 3 (correct, its engine
                         holds D), the others restored
    press a state-1 pad  jumps ~0.3 s earlier in the same hold (no load)

So a state-3 press = load + jump: the delay the testers hear. On the deck it
sounds like a pause. Not new; it was there since paging exists, and 1.1.1
only removed it for pads NOT used on the other page.

What the deck does to preload (decompiled, Ghidra `~/ghidra-work/out`):
- `FUN_08D38E80` (poll, gated PADREQ `0x0B6C42C8`==1 && PADEVAL
  `0x0BA14ADC`==1 at caller `0x08D4BDB2`): per pad `FUN_08D38BEC` -> 3 =
  "needs load" -> state 5 (both arrays `0x0B6C3C78`/`0x0B6C3C68`) and
  `FUN_08D3880A(pad)` = append the pad number to the 3-word queue
  `0x0B6C3C94`. State 4 (loop cue) goes to a second path that sets PADEVAL=2
  and runs `FUN_08D38696` -- most likely the "re-cue" the deck did on
  2026-11-17 when both gates were forced.
- `FUN_08D385B4` = load-complete consumer: pops the queue, 5 -> 1.
- `FUN_08D3974A(pad)` = the press-side loader (DSP command via
  `[0x08D39878]`, state 5, queue) followed by jump bookkeeping.

TRIED (emulator only, never on a deck): mark the paged pads 5 and queue them
directly. Result: the queue is never serviced (no DSP load command was sent),
pads stay 5 and presses are DEAD. Do not ship that. The preload needs the
DSP command that `FUN_08D3974A` sends without its jump part, or the poll
path above with PADEVAL kept out of the state-4 branch. Both need one
read-only deck capture first: after CALL on a stock deck, log PADREQ,
PADEVAL, the two state arrays and the queue at ~20 Hz (the emulator never
runs the poll after CALL, so the deck is the only ground truth).

Overview markers for D-H ("only appear when you enter the page; show all
eight in different colours"): the stock bar draws markers for the three
live slots only; our module relabels them D/E/F while page 2 is up (hp.c
lbl_update). Showing all eight at once = drawing our own five extra
markers on the overview layer. Feature work, not started.

### 13b. 2026-11-22 user: "when I put a hot cue on D it calls it A etc"

This is the known §11 limit, and it is not new. The deck keeps only three cue
slots and labels them by slot. A cue recorded on D lives in slot 1, so the
marker says A. Our relabel (hp.c `lbl_update`) only applies while page 2 is
showing on PERFORM or the main screen. Everywhere else, and once you page
back to A-C, the deck's own A B C labels come back.

The real fix is the same job as the cable tester's request ("show all eight
on the bar, in different colours"): draw markers D-H ourselves on the
overview (and later the centre waveform), from `hc_x*` / `hc_ram_*` times and
the track length, independent of the three slots. Then the slot labels can
stay stock. Not started.

## 14. 2026-11-22: all eight cue markers on the overview, each in its own colour

Fix for §13's "show all eight on the bar" request and §13b's "D is labelled
A". Emulator only; not on a deck, nothing committed.

Where the deck draws its markers (emulator, `draw_log` + list dump): a layer
of its own, **528x60**, repainted every frame and presented at **(108,399)**
by its own small flush list -- the same shape as the UI composite list
(`w[13]=0x4C` src = layer, `w[16]=0x58` stride = 528, quad `w[27]` op 0x82,
`w[29]=0x0210003C`, `w[31]=0x006C018F`). Per set live slot: triangle sprite
`0x083BA610` (16x5, a 9-px triangle) at `(col+4, 4)`, the slot's label
picture (8x9, `0x083B9130/0x083BA330/0x083BA450`) at `(col+15, 0)`, colour
`0x0700` on key `0xF81F`, `col = slot +0x14 (1/150 s) * 500 / 0x0C0E6D1C`
(checked against all three stock markers).

`tools/hotcue8/hc.c` `markers()` runs on the flush that presents that layer
(main screen + PERFORM only, MODS OFF = stock):
- page 1: the stock A-C are left untouched; D-H are drawn.
- pages 2/3: the deck's three slot markers sit exactly at our D-F / G-H
  (same time word) and say A B C, so they are erased first, then all eight
  are drawn -- every cue once, with its own letter.
- A-C use the stock colour read from the triangle sprite (so a theme that
  recoloured it is followed); D orange `0xFC60`, E cyan `0x07FF`, F pink
  `0xF8B6`, G yellow `0xFFE0`, H lavender `0xA41F`.
- The layer is below the TOUCH FX panel (y 66..311), never under it.

`hp.c lbl_update` is **retired** (kept behind `-DHP_LBL`): it rewrote the
deck's shared label artwork, and the markers above make it pointless. The
stock pictures now always read A B C.

Room: the 8-pad grid's press-borrow state and code (`hc_saved`,
`restore_slot`, `drop_press`, `key`, …) were still compiled although the grid
is out (`HC_GRID`); now they are out with it. hc.bin 7,190 B, `_end`
0x09791EF0 (272 B under 0x09792000).

Gates (fixture `$TMPDIR/hc_rb_s0_loaded.pkl`): new
`tools/hotcue8_markers_test.py` PASS (BROWSE: nothing drawn; PERFORM pages
1/2/3/1 and the main screen on page 2: all eight markers, right letter, right
colour; stock pictures never rewritten; MODS OFF: the deck's three only);
`hotcue8_test`, `hcpad_test` (label check now "pictures stay stock"),
`hotcue8_repaint_test`, `touchfx_hc_test` PASS. Screenshots
`screenshots/hotcue8/markers_p{1,2,3}.png`, `markers_main_p2.png`,
`markers_pages_bar.png`.

Not covered: BROWSE also shows the bar but is out of scope (gated off, so it
shows the deck's own slot markers there); the centre waveform's markers are
untouched; deck timing (we draw at present time, the same pattern the pad
letters and the phase meter use on the deck).

### 14b. 2026-11-22 later: A-C coloured too + UTILITY > HOT CUE COLORS

User: "do A-C in different colours too and have a utility setting for the
colours". New byte `MSHCCOL = MS + 0x7FB` (tools/mysettings.py; free, next to
HOT CUE GATE / VINYL BRAKE). New UTILITY row **HOT CUE COLORS** (after HOT
CUE GATE; NOURS 12 -> 13, count 16 -> 29) with three values:
- `8 COLORS` (0, default): every letter its own colour -- A green `0x07E0`,
  B red `0xF8C3`, C blue `0x4C9F`, D orange, E cyan, F pink, G yellow,
  H lavender. On page 1 the deck's A-C markers are now erased and redrawn too.
- `A-C STOCK` (1): A-C in the deck's colour (page 1 keeps the deck's own
  markers untouched), D-H coloured -- the first version above.
- `ALL STOCK` (2): all eight in the deck's colour.
hc.c build gets `-DMSHCCOL` (build.sh default MSOFF + 10, so existing callers
need no change); hc.bin 7,206 B, `_end` 0x09791F00. utility/build.sh passes
MSHCCOL; ut ends 0x09795B78. `tools/hotcue8_markers_test.py` now checks all
three settings on pages 1 and 2 (PASS); `tools/utility.py` row positions from
the end shifted by one and the new row is edited both ways.
Screenshot comparison: `screenshots/hotcue8/markers_settings_bar.png`.

## 15. 2026-11-24: "the first press after a page change pauses" (Reddit, 1.2)

Report: after changing hot cue page, the FIRST press of each pad pauses the
track and re-cues to the cue point; the second press plays normally.

**What the pause is** (our emulator, real audio-chip program, scratch traces
+ `tools/hotcue8_pagepause_test.py`):
- A pad whose state word (`0x0B6C3C78+4k`) is 3 makes the press LOAD the cue
  (press path `0x08D391E6` -> `0x08D38F8E` says "load" for 3/4 -> `0x08D3974A`
  -> state 5, queue `0x0B6C3C94`, -> `0x08D38696` -> load message 0x7DA built
  from the live slot by `0x08D30D22`). The audio chip goes 2 -> 1 (loading)
  -> 4 -> 2 and the playhead sits ON the cue for ~136M steps (~0.33 s of
  deck time): that is the pause. A pad at 1 (with `0x0B6C3C68+4k` = 1) plays
  at once; the chip never leaves 2.
- **There is no silent preload.** Sent with no press, the load message alone
  (host call of `0x08D30D22`, empty queue) still moved playback to the cue
  and held it for the same time. The stock deck only loads pads inside the
  track-load sequence (poll `0x08D38E80`, called at `0x08D4C286` while PADREQ
  `0x0B6C42C8`==1 && PADEVAL `0x0BA14ADC`==1; the tail then sets PADREQ=0,
  mode=2 and calls `0x08D3A8AC(0)` = cue the track -- exactly the "re-cued the
  track" we saw on 2026-11-17 when both gates were forced). So a cue whose
  audio the engine does not hold costs one load = one pause. Avoiding it
  would need a new "fill pad cache without seeking" path in the player
  engine / audio-chip program (key-shift-sized RE), not a RAM write.
- **What can be skipped:** the engine records, per pad p, which cue its
  cache holds: `0x09D247A0+p*0x68` = 1 once loaded, `0x09D247C4+p*0x68` = that
  cue's time in 1/150 s (same record the stock loader `0x08D38BEC` compares
  with the slot before it asks for a load). Before this change every page
  change wrote 3 into all three pads, so coming BACK to a page whose cues the
  pads still held reloaded them anyway.

**Fix** (`tools/hotcue8/hc.c` `pad_reload`, "KEEP A CACHED CUE"): when paging
(or `p1_restore`, `set_pad`) puts a cue on pad k and the engine record for
pad k+1 says loaded with exactly that time, and the cue is not a loop, the
pad gets 1/1 (instant) instead of 3/0. `hc_trust` limits this to records
written by a load in THIS track (a pad seen going 3/5 -> 1 since the last
track change). `hc_fast` counts skipped reloads. hc.bin `_end` 0x09791FE0
(32 B under 0x09792000). hcpad must be rebuilt after (hc symbols moved).

Effect for the DJ: the first press of a cue that is not cached still pauses
(unchanged, unavoidable); going back and forth between pages no longer
re-pauses pads whose cue is still cached (e.g. D, page 1, page 2, D = instant;
A-C after visiting D-F without pressing were already instant since 1.1.1).

**Gate** `tools/hotcue8_pagepause_test.py` (fixture `$TMPDIR/hc_rb_s0_loaded.pkl`;
`HC_DIR=` tests a saved build). Each press reports whether the audio chip had
to load (state 1/4 seen) and where the playhead landed:
first A / first D / A after D / D after A / first E = load (expected);
second A / second D / D after a page round trip / E after a round trip =
no load, plays on. New build PASS (hc_fast 3); old build FAILs exactly the
two round-trip presses (loads again).
Emulator race found on the way: back-to-back loads with no pause between can
lose the track or leave the chip in state 4 -- in BOTH builds, at different
timings (old at PP_W1=100M/250M, new at 0) -- so the gate waits 250M steps
between the two load steps.

Not on a deck. Deck check: load a track, PERFORM, page to D-F, press D
(pause, expected), page to A-C and back without pressing, press D: no pause.

## 16. 2026-11-24: coloured pad strips + the side-switch return

Cable-tester report (1.2):

> the buttons themselves are all either green or orange (for saved loops),
> with no colours displayed ... once D-H cues have been used, the first three
> A-B-C cues are no longer coloured. When pressed again, they also start
> activating with a delay ... I can switch between ABC and DEF using the side
> switch

The bar markers were already per-letter coloured (§14b). The pads were not:
`letter()` painted the cue-set strip fixed green. Two changes in
`tools/hotcue8/hc.c`:

1. **Pad strip colour.** The strip now uses `MK_COL[idx]`, the same palette
   as the markers (A green, B red, C blue, D orange, E cyan, F pink,
   G yellow, H lavender). It is drawn for a set pad whose state is not 1
   (the firmware draws its own bar once a pad is loaded). The UTILITY
   HOT CUE COLORS byte still controls the overview markers only; the pads
   always take the palette.
2. **Do not save D-F over A-C.** `hc_hook` ran `p1_save()` whenever page 1
   was showing. The deck's own side switch moves `HCPAGE` without calling
   `load_page()`, so on the first flush back the live slots were still D-F
   and `p1_save()` copied them over the saved A-C bytes. Those bytes are
   what `p1_have()`/`mk_col()` use for the A-C letters and bar markers, so
   the colours disappeared (and the saved models were wrong). `p1_save()`
   now runs only when `hc_pagewas` -- the page the pads really showed -- was
   already 0. The deck restores its own page-1 slots; the next flush saves
   them again. `hc_pagewas` became a `u8`.

The first-press load after D-H is unchanged and inherent: if the engine no
longer caches that cue, the press must load it (§15).

Size and gates (2026-11-24):

| check | result |
| --- | --- |
| `hc.bin` end | 0x09791FC8 (56 B under the 0x09792000 light-mode boundary) |
| FPU instructions | 0 |
| `tools/hotcue8_repaint_test.py` | PASS (pixel-identical return, unused pads stay loaded) |
| `tools/hotcue8_markers_test.py` | PASS (all three colour settings) |
| `tools/hotcue8_test.py` | PASS (paging, swipes, REC, modes) |
| `scratchpad/hc_colour_check.py` | PASS (D/E/F strips = palette; A-C copy survives a simulated side-switch return) |
| `tools/hcpad/build.sh` | rebuilt (hc addresses moved), `_end` 0x09793414 |

Screenshot: `screenshots/hotcue8/padcolour_check.png`. Not on a deck yet.
Deck check: PERFORM page 2 -- D/E/F strips in three different colours;
page back with the side switch -- A-C still coloured; the first press on a
pad whose cue is not cached still takes the short load.
