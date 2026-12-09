# Instant stem mute: what if the `media` build is not instant and clean?

Written 2026-11-24, before the `media` build has been on a deck. This is a
hand-over for whichever agent reads the next deck result. It covers:

- what the build should do;
- the likely ways it can fail on hardware, and how the probe tells them apart;
- the fix for each;
- the bigger route if this whole design runs out.

Read first: the tail of `docs/STEMS_MUTE_LATENCY.md` and CLAUDE.md
sections 177-190.

## 0. Where things stand

| build | delay | clean? | status |
|---|---|---|---|
| 1.0 `stock` | ~30 s | yes | shipped up to 1.1 |
| 1.2 `clean` (4.5 s read-ahead, no rewrite) | ~5 s | yes | **hardware proven, shipped** |
| `instant` (rewrite on the player task) | ~1-2 s | **crackle** (deck `drbump 2`) | dead |
| `media` (rewrite on the file-reading task) | emulator 0.09 s | emulator clean, overtaken 0 even when slowed 1.4x | **not on a deck yet** |

How `media` works, in one paragraph: the deck's file-reading task spends most
of its time asleep in our `throttle()`, waiting for the audio chip's buffer
(LEVEL word `0x11837CD0`) to drain below 340 blocks (4.5 s). During that wait
it now checks the PERFORM stem mask. On a change it rewrites the
already-buffered blocks in the chip's DDR ring through the host port, one
block per turn with a 1 ms yield. It starts 8 blocks ahead of the playhead.
While the rewrite runs, the deck's reads are held down to 300 blocks. One
muted stem is computed as "stored mix - that stem", so each block needs one
stick read.

**The hard floor of this design:** the 8 blocks the rewrite leaves alone are
~0.11 s, plus the chip's own read-out (PSLOT ±2 blocks). A rewrite on a ring
the chip is reading can therefore never be below ~0.1 s. That is fine ("instant"
for a DJ). True one-block latency needs mixing at the output (section 4).

## 1. Predictions, most likely first

These are judgements, not measurements. The 11-23 deck run is the main input:
the rewrite cost ~7 ms per block on hardware (5 ms work + pace), while the
emulator writes ~3x faster than playback.

### P1. It works, but the first tap has a small tick (~40%)
Mute heard within ~0.1-0.3 s with `overtaken 0`, but there is a short click at
the moment it switches. Likely causes:
- the first rewritten block (playhead + 8) lands while the chip is already
  copying it out (the DMA reads at PSLOT ±2, and the deck's playhead word lags
  on hardware: see CLAUDE.md §165, "PLAYBLK is NOT the playing block");
- or the fade is too short.

**Tell-tale:** probe clean (`overtaken 0`, `closest >= 2`), the ear hears one
tick per tap and nothing after.

**Fix:**
- Raise `DR_FIRST` 8 -> 16 or 24 (0.2-0.3 s; still "instant").
- Lengthen the fade on the first block (`sm_drfade` path in `dr_run`): fade
  over 2 blocks, not 1.
- Both are one-line `-D` changes in `stems_apply.py` BUILDS `media`.
  Re-run `stems_shortahead_emu.py DR=1` after.

### P2. The tap is noticed late: 1-5 s, but clean (~20%)
The rewrite only runs while the file-reading task sits in `throttle()`. If the
deck reads in bursts, the task may be outside the wait (between reads, or
inside a stick read) when the tap lands. It then only sees the tap at the
next read. Separately, with the chip full and no read pending, the task may
not be in our code at all.

**Tell-tale:** `drmed` (blocks rewritten from the read wait) is 0 or small;
the mute arrives at roughly 1.2's 5 s; `holds` counters are low.

**Fix (in order):**
1. Arm the pass from a second, cheap place: the player-task poll pool
   `0x08C1D56C`. Only to SET a flag, never to write blocks (that was the
   crackle). The media task picks the flag up on its next turn.
2. If the media task is simply not waiting often enough, keep one read
   "parked": hold the deck's next read in `throttle()` unconditionally while
   the buffer is above the floor. The task then always sits in our wait.
   Watch `lvlmin`: it must stay >= 280.

### P3. Overtaken again: crackle, drums flicker back (~15%)
`overtaken` (drbump) > 0. On the deck the rewrite is slower than the
emulator's 1.4x-slowed model: stick reads and host-port waits behind the
SH's own audio feed.

**Tell-tale:** `overtaken` >= 1, `closest` 0-1, `rewrite cost average` > 8 ms,
`per block: stick read` large.

**Fix:**
- Start further ahead (`DR_FIRST` 24-40). Costs latency, buys margin.
- Rewrite FAR-to-NEAR is wrong (blocks near the playhead go first), so keep
  near-first, but make the first N blocks cheaper: precompute them before
  the tap. Keep the one-plane result ("mix - stem k") for the next ~16
  blocks of every stem, ready in SH RAM, so the first writes need no stick
  read. ~16 blocks x 4 stems x 4.7 KB = ~300 KB; needs a deck-surveyed cave
  (the 0x0972B000..0x0980F000 band is proven free in all states).
- Larger stick reads (`PCN` 8 -> 16).

### P4. Clean and fast, but playback slows or stutters elsewhere (~10%)
Holding reads down to 300 blocks pushes the chip near the deck's own
low-buffer rule (~240 blocks = the deck slows playback). Or the file-reading
task, now busy writing, delays the deck's other stick work (browse, the
waveform, hot cue loads).

**Tell-tale:** `chip buffer level lowest` < 260, TIME lags, or a far hot
cue/beat jump stalls.

**Fix:** `DR_FLOOR` 300 -> 320; drop the hold as soon as a far jump starts
(the run rule already lets the first 340 blocks of a new run through; check
`sm_drprio` around a jump).

### P5. Crackle with `overtaken 0` (~10%) -- HAPPENED 2026-11-24, see STEMS_MUTE_LATENCY.md tail (stems 25 ms off the mix + louder master; fixed in stems4.py + sm.c `exact` flag)
Something other than the race. Candidates:
- **Wrong base.** The one-plane path assumes the ring holds the previous
  mix. `drchk 2`, or a non-zero `drsubf`, means the base check failed. It
  should then fall back to the four-plane re-sum; if it did not, that is a
  bug.
- **Torn writes.** The chip writes the block header after the data
  (`0xC0032080`). Writing a block whose header the chip is rewriting at that
  moment could tear it. The fix: check the label word before AND after the
  write, and redo the block on a mismatch.
- **Port contention with the SH's own feed.** The SH pumps MP3/PCM through the
  same host port. Make sure every write is in the 8-piece interrupt-off
  pattern and that HPIA is restored (`dr_put`).

**Tell-tale:** clean probe counters, crackle anyway. Capture the chip ring
around the playhead right after a tap: `stems_ringcheck_emu.py` logic, but
read-only on the deck. A ring-map reader already exists:
`tools/stems_ringmap_deck.py` (build with `-DSM_MAP`).

### P6. It just works (~25%, overlapping P1)
`overtaken 0`, `closest >= 2`, mute in well under a second, unmute clean. Ship
it as the 1.3 stems build (`stems_apply.py` default `media`). Keep `clean` as
a fallback option.

## 2. What to collect at the deck (whatever happens)

- Seconds to mute, by stopwatch or the TIME display.
- Crackle: none / one tick / repeated. Unmute the same.
- The full `stems_probe.py` output. It is saved under `docs/deck_logs/`.
- Whether the track is MP3 or WAV/AIFF. The chip's decoded ring is the same
  either way, but the file-read rate differs.

## 3. Decision tree

```
overtaken > 0 ................................ P3 (start further ahead / precompute)
overtaken 0, drmed ~0, delay seconds ........ P2 (task not in the wait)
overtaken 0, one tick per tap ............... P1 (DR_FIRST / fade)
overtaken 0, crackle throughout ............. P5 (base / torn writes)
lvlmin < 260 or TIME lag .................... P4 (floor)
clean and < 1 s ............................. ship it
```

Each P1-P4 fix is a `-D` flag or a few lines in `tools/stems/sm.c`. Each
needs the native test plus `stems_shortahead_emu.py DR=1`, then a deck round.

**Space:** the module ends ~0x0984347C, and the limit is 0x09844000 (TOUCH FX).
That leaves ~2.9 KB. The precompute cache in P3 must live elsewhere
(deck-survey first).

## 4. If the rewrite design runs out: mix at the chip's output

This is the only route to a truly perfect mute (one block, 13 ms, nothing
ever "already buffered with the old mix").

**Idea:** stop baking the mix into the ring. The ring holds the four stems
(or mix + three stems), and a small DSP routine sums them on the way to the
output with the current mask. A mute then changes the next block the chip
sends, at once.

What exists already:
- **A proven DSP hook.** The MT block puller call at DSP `0xC0008D64`
  (key shift and TOUCH FX use it, hardware-proven, re-pointed through
  `ksh.c`'s live HPI install). The pull is where a per-block mask could be
  applied.
- **The live install route.** `tools/keyshift_dsp/ksh.c`: no DSP reset.
- **Rules learned the hard way:**
  - never WRITE the staging buffer `0x1182AD70` (right-channel static on
    silicon);
  - read it, write our own buffer, and re-point the stretcher's loads.

What is missing (the real work):
1. **Room in the chip's DDR for the extra planes.** The firmware never
   touches DDR at or above `0xC2000000`. Whether the DDR is 64 MB is unknown:
   run `tools/ddr_size_probe.py` on the deck first (read-only). A 4.5 s window of 3 extra stereo float
   planes is only ~6.5 MB, so even a modest free area is enough.
2. **Getting the planes into DDR in step with the ring.** The SH would have
   to write the stem planes for each block the deck reads (same host port
   path `dr_put` uses, ~3x the current traffic), keyed by block label.
3. **Covering MASTER TEMPO off.** With MT off the chip uses the resampler
   path (`0xC000FE88`), not the puller. That path needs its own hook, or
   stems would require MT on (like key shift and TOUCH FX do today).
4. **The DSP home.** TOUCH FX and key shift already compete for the one
   proven DSP code home (loader padding at `0xC005F4C0`, 2,496 B). A stems
   mixer needs a bigger deck-surveyed DSP code area. The same blocker holds
   Echo/Flanger/Reverb, so that survey pays off twice.

**Size:** weeks, not days. It is the 1.4/2.0 route if `media` stalls at
"good but not perfect". Do the DDR probe at the next deck visit regardless:
it costs one read-only session.

## 5. Cheap fallbacks that are always available

- Ship `media` with `DR_FIRST` 24-40 (0.3-0.5 s) if that is the clean
  setting. Users will call 0.5 s instant.
- Keep `clean` (5 s) as the default and offer `media` as "Instant stem mute
  (beta)" in the Mods page.
- Never ship anything that crackles. The 1.2 build is clean, and users noticed
  the 11-23 crackle at once.
