# View engine: the deck draws your own screen design

Goal: whatever someone designs in Studio (tools/screen_spec.py: stacked
blocks or free pieces) shows on the real XDJ-700 main screen, live.

## How (same proven technique as TOUCH FX, which works on hardware)

Studio COMPILES a design into one data blob (tools/viewengine/compile.py);
a small deck module (tools/viewengine/ve.c) uses it:

1. **Background picture, drawn once.** Everything that does not change
   (boxes, lines, labels, chips, your own text, buttons, tile frames) is
   rendered on the Mac with the real fonts into one 800x480 picture,
   stored run-length packed with a row table. The deck paints it into the
   UI layer only when needed (first frame per layer buffer, after another
   screen was shown).
2. **Live fields, redrawn only when their value changes.** Title, artist,
   time left, BPM, tempo, key, Camelot, bar.beat, beat dots, progress bar.
   Each field knows its rectangle; the deck restores that rectangle from
   the background picture, then draws the new text from a small glyph
   table (pre-rendered on the Mac at exactly the size the design uses,
   4-level smoothing like the deck's own text).
3. **Stock drawing switched off on the main screen.** Every draw command
   in the UI-layer lists becomes a NOP (TOUCH FX strip technique), and the
   firmware's CPU text drawer is skipped there -- so nothing paints over
   the design and the deck never repaints the whole screen per frame (the
   10-11 TOUCH FX freeze lesson).
4. **Waveforms.** Milestone 1: the firmware's own centre-waveform and
   overview layers are kept and their present quads are moved/scaled into
   the design's waveform and overview rectangles (the 2D engine scales).
   Milestone 2: our own waveform drawing (3-band colours of the design,
   playhead position, zoom) from the PWV7/PWV6 data the centre-RGB mod
   already snapshots.

## Milestones

- M1 (emulator): compiler + engine; background, live fields, stock
  switched off, waveform/overview layers moved. Emulator screenshots of
  the user's design vs Studio's preview.
- M2: own waveform + overview drawing (colours, playhead, zoom match
  Studio).
- M3: touch -- the stock touch zones (table 0x080D5D38) moved to where the
  design puts BROWSE / MENU / VINYL BRAKE / SLIP / ... buttons; pieces the
  design leaves out get no zone.
- M4: safety on the deck -- stock popups/warnings must still show (detect
  them and step aside), LINK tracks, light mode, MODS OFF = stock;
  deck-survey a memory home (emulator home 0x09A00000 is NOT surveyed);
  installer + Studio "Send to deck"; first deck look.

Cover art: the deck has no picture decoder we can call yet -> the cover
piece shows a plain tile on the deck (Studio preview shows the real cover).

## Status 2026-12-08: M1 works in the emulator
- tools/viewengine/compile.py (design -> blob: Studio, Big wave, from-
  scratch = 29-54 KB), ve.c + vehook.S (7.3 KB, no FPU), build.sh,
  tools/viewengine_test.py: PASS for studio / big-wave / from-scratch on
  cache/user_icbto_playing.pkl. screenshots/viewengine/.
- Live on the emulated deck: title, artist, key, Camelot, bar.beat, beat
  dots, time left (+ warn colour), BPM incl. tempo, tempo %, progress bar.
- Facts learned: the stock live layers (centre waveform 504x143, overview
  504x34, pos bars 512x5, playhead 8x43, ticks 500x6, cue layer 528x60) are
  presented by their own lists through the same flush pool, list stride
  1600 like the UI lists; their quad corners are INCLUSIVE (BR = TL+size-1).
  Live-layer quads are moved (2D engine scales), every other draw command
  in 1600-stride lists on the main screen is NOPed. The CPU text blender is
  skipped for pixels inside the UI layer buffers.
- Next: M2 own waveform/overview drawing in the design's colours (the
  stock layers stay blue and keep their black margins).
