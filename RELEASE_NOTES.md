# XDJ Mod Studio v2.3

The last big release. After this one: fixes.

## New

- **Set recorder.** The deck writes down what you do while you play (tracks, jumps, loops, tempo, key), and what a linked deck does too. Afterwards **Home > Set to DAW** turns it into a project: one audio file per deck, all lined up, plus an Ableton Live set, a Reaper project and a tracklist. For Logic, drag the deck files in. Add your own recording of the mix and it is lined up as well. **It is off until you switch it on**: UTILITY > SET RECORDER, on the deck with your stick in, before you play. There are no faders or EQ in it, because the XDJ-700 never sees your mixer. Stem mutes and Touch FX are not in the project yet. A linked deck without the mods is less exact (about 10 to 20 ms).
- **BUILD UP** on the PERFORM screen: SWEEP, ROLL, RISER, CHOP, ECHO or WASH over 2, 4, 8 or 16 bars. It ends on the first beat of a bar by itself.
- **SMART**: shows what mixes with the playing track, best first, in the list you have open. With an energy button (more, less, same), and a heart for pairs you played before.
- **BPM and key in the track lists**, the key in colour. Tracks that do not mix with the playing one are dimmed, tracks you played tonight get a tick.
- **MY SET**: the tracks you played tonight, on the deck.
- **Instant doubles**: hold SYNC for a second and the deck loads the other deck's track and joins in at the same place. Needs two linked decks.
- **Key shift in fine steps** (cents).
- **Touch FX without MASTER TEMPO.** Four **presets** that play while you hold them, SAVE for your own, and **ECHO OUT**: the track is cut, the echo rings away and the deck stops by itself.
- **Set helpers**, each with its own tick: track end warning, MIX OUT countdown, a safety loop at the end of a track, set time, phrase colours over the waveform.
- **Gig recap** (Home): a tracklist of your night, from the deck's own history.
- **Five new designs in Community**: Blueprint, Paper, Acid, Night-drive and Terminal. Your own designs can have a menu button for everything you left off the screen, and big live cover art.
- **Far more fits in the update file**: the big effects engine (Echo, Flanger, Reverb, the new Roll), themes, SMART and the set helpers. Leaving out the deck's other 17 languages makes room for it.

**Good to know:** everything here passed its tests in the emulator. On a real XDJ-700 we have tried the new PERFORM pages, SMART and the new designs. **The set recorder and instant doubles have not been on a real deck yet**, and not every smaller item has. Try them at home before a gig, and tell us how it went.

## Fixed

- Wrong track title and flashing waveform colours after loading a track whose name starts like the one next to it in the list.
- Tracks without colour data had a black box instead of a waveform in the day looks.
- A LINK track without colours could show the waveform of the last track.
- BLUE/THEME waveforms were white on white in Minimal (day).
- With nothing loaded, the looks kept the last track's name, cover and beat ruler in some cases.
- Beat grid shifts made on the deck (hold the knob: GRID) now move the beat lines and the phase meter in the looks too.
- SMART or the track filter finding nothing, then switched off, left the list empty.
- Track filter: key names of the previous stick were used after changing sticks.
- Text in some looks left specks of the last title behind.

# XDJ Mod Studio v2.2.1

- **Fixed: making the mods file stopped at the themes** as soon as you had saved a theme of your own (Theme Builder or Community). The deck has room for 9 themes, and the app now makes them fit: your own themes and the theme you start with go on first, and built-in ones are left out if there is no room. The log says which. A theme with its own button colour needs more space, so then it is about 7. The same fault stopped the cable install and the emulator.
- **New: phase meter like the original** (Look page, for the looks with a beat ruler, such as 3000 and 1500X): 8 beats with "now" in the middle, as on the deck's own screen. Off by default. Tested in the emulator, not yet on a real deck: tell us how it looks on yours.

# XDJ Mod Studio v2.2

**Merry Christmas! 🎄** Thank you to everyone who tested, reported bugs and helped out this year.

## New

- **Starting settings**: choose in the app what UTILITY is set to when the mods load (theme, vinyl brake, hot cue gate, hot cue colours, key display, phase meter, linked decks). No more picking them again after every power-off.
- **Your settings are back when the deck starts.** What you set in UTILITY (mods on/off, look, theme, waveform colour, phase meter, vinyl mixing mode, hot cue colours, quantize beat value, key display, linked decks) is saved on the USB stick in the deck and comes back at the next power-on. The stick needs a rekordbox library: they are kept in the track filter's own file. Vinyl brake length and hot cue gate always start as set in the app, so a long brake never surprises you. Writing a new mods file with other choices in the app counts once over the saved ones.
- **LINKED DECKS** still shares every change live. A deck that is already running decides, and the shared settings are saved on both sticks. OWN SETTINGS keeps a deck out of it.
- **Vinyl mixing mode** (UTILITY): mix by ear. Takes the BPM, the beat meters and the SYNC and MASTER buttons off the player and PERFORM screens, in every look and on the deck's own screen. Turn SYNC off before you switch it on.
- **MODS OFF is all stock**: the theme goes too, and UTILITY only shows the MODS row. With no USB stick in any deck and no track loaded, the mods go off after 3 seconds and come back with the next stick.
- **UTILITY rows in a new order**: track filter first, then the screen, then what you use while playing. Turn the knob all the way and you are on MODS.
- The five points above, and the fixes marked (d) below, are the work of **diogoaraujo017**, who tested their version on three linked decks. Thank you!
- **Profiles**: save your mods, look and starting settings under a name, use them again, or save them as a file for another computer or the second deck.
- **Ready for tonight?** (Home): one button checks your stick for missing files, tracks the deck may refuse, tracks without analysis or 3-band waveforms, stems files that need a repair, and a mods file that is out of date. It changes nothing.
- **Cue sheet**: print or save a playlist with BPM, key, length and cue times.
- **Your own 3-band waveform colours** (Look page), in every look that comes with the app.
- **Day look first, night look later**: the deck changes from the day version to the normal one 1 to 12 hours after it was switched on, when no track is running.
- **Copy from my deck**: reads the settings your deck has now and makes them the starting settings.
- **Mod setups in Community**: share which mods you use and how the deck starts.
- **Time to the next cue** next to the bars, in the looks that show the bars.
- **ECHO, FLANGER and REVERB in TOUCH FX.** Echo follows the beat (1/8, 1/4, 1/2, 3/4, 1 or 2 beats), slide up for more repeats. Reverb: right = longer, up = brighter. Echo and Reverb ring out when you let go. They work together with the key shift. Cable or USB stick install only; the all-in-one update file keeps Filter, Crush, Gate, Pitch and Roll.
- **ROLL plays over the track.** Hold it and the part under your finger repeats (1/16 to 2 beats) while the track runs on underneath, so letting go puts you where you would have been. Slide down for a darker sound. The all-in-one update file keeps the older ROLL, a loop that holds the track (1/16 to 4 beats).
- **TOUCH FX**: GATE follows the beat: 1/2, 1/4, 1/8 or 1/16.
- **Starting settings in the update file (UPD)** too, except the theme and the night look.
- **Your own look is in UTILITY > SCREEN LOOK** too (normal and day), next to the built-in ones.
- **Quick cable install (beta, needs your USB stick).** Only a small stick reader goes over the cable, in about a minute; the deck then loads the mods from your stick. Nothing is flashed, and switching the deck off clears it. Tell us if it works on your deck. Sending everything over the cable (20 to 30 minutes, no stick needed) is still there.
- **After an install the app says what went in and what didn't.** Before, a mod that was skipped was one line in a long log.
- **Report file** (Settings): one text file with the logs for when something doesn't work. Your name, folders and serial numbers are taken out, and nothing is sent.
- The mods you tick are remembered when you close the app.

**Good to know:** the redrawn phase meter is new. The deck's own row was checked on a real XDJ-700, the upper row for a linked deck only in the emulator so far. If it looks off with two decks, please send a video.

## Fixed

- **Beat grid on the big waveform** (all looks, reported for the CDJ-3000 look): about every third beat had no line at all in the CDJ-3000 look (fewer in the CDJ-1500X look), and the lines were tiny. Every beat now has a line, longer and brighter, that also runs faintly behind the waveform; the first beat of each bar is twice as wide (red in the CDJ looks).
- **SEARCH keyboard was invisible in every look** (GitHub #21). Every look now has its own keyboard, in its own style, for SEARCH and HISTORY NAME.
- **TOUCH DISPLAY CALIBRATION was covered by the look** (GitHub #22), so the "+" marks could not be seen. It is the deck's own screen now.
- **Pads on the PERFORM screen of the looks could ignore a press** (GitHub #22): if the first touch reading landed just beside a pad, or moved while your finger settled, nothing happened, however slowly you pressed.
- **Live stems could glitch after a mute**: the muted stem came back for a moment, or there was a click when you tapped a second stem quickly. The new mix is now read in one go before it is played, every change is a short fade, and loud tracks are no longer slower than quiet ones. The mute is also heard sooner.
- **Beat jump presses could be ignored in the CLASSIC look too** (GitHub #22): a press that first touched just beside the pad, or slipped while the finger lifted, did nothing. Now it counts, and the pressed pad's number is orange until the deck has jumped.
- **Hot cue letters above the overview no longer overlap** when cues are close together: all triangles first, then the letters side by side, like the deck does it. The deck's own second copy of the marks under the overview is gone (HOT CUE COLORS > ALL STOCK keeps it).
- **The CDJ-3000 look keeps its waveform colours left of the playhead.** The blue bass used to turn orange there.
- **No more flash of the theme colour** when you switch on or take the last USB stick out, and the look appears sooner after switching on.
- **Quick beat jumps with 32 or 64 beats could get lost** when the mods were flashed as an update file (GitHub #20, #22): the retry that the cable and stick installs have is in the update file too. Update files also have about 10 KB more room, so more mods fit together.
- **Waveforms could show the previous track** for a whole track, big waveform, overview or both. (d)
- **Phase meter with linked decks**: it could follow the wrong player with three decks, the other deck's row was missing until it had played two beats, and it drifted by up to half a beat. The deck that is the master shows the other deck in the upper row. In the looks the ruler could run up to 40 ms behind the waveform, and two synced decks looked slightly apart: everything in one picture now shows the same moment. Both rows start at the same place now, and the beats are drawn to the scale of the big waveform, at every zoom: each beat sits right above its line. (d)
- **Changing the theme, MODS OFF and ON** stopped the deck for about 5 seconds. (d)
- **Changing the look**: could freeze the deck, and the classic screen flashed up in between. The old look stays until the new one is ready. (d)
- 3-BAND over LINK shows as soon as its data has arrived. (d)
- Changing the theme no longer holds up everything else on the deck. A stick put in at that moment could be dropped.
- Day mode: lettering on coloured buttons (USB, QUANTIZE, MASTER) had ragged edges.
- Linked decks: while the second deck waited for its track to end before changing its look, its screen stopped for a moment every second.
- Linked decks: a damaged LOOKS.BIN made the second deck send its old look back to the first one.
- Using a look from Community deleted your own saved design. It is kept now (also as a profile, if the new one takes its place).
- Other web pages open in your browser could reach the app while it was running. Now only the app's own window can.
- Two settings changed at the same moment could get lost or show an error.

---

# XDJ Mod Studio v2.1.1

Fixes for the first 2.1 reports. Thank you for writing in.

## Fixed

- **The second deck froze for a while when a look was changed on the first**
  (LINKED DECKS). The linked deck read the whole LOOKS.BIN over the LINK cable
  in one go and its screen stopped until all of it had arrived. It now reads
  it a piece at a time between screens; the deck keeps running and switches
  over when the look is complete.
- **SYNC in the looks.** With SYNC on, the looks showed the tempo fader instead
  of the synced tempo: the BPM did not follow the master and moving the fader
  changed the numbers while the deck said "cannot change tempo". The looks now
  show the same tempo and BPM as the deck's own screen.
- **CDJ-3000 phase meter was stretched.** Its beat ruler drew one beat every
  48 pixels; it now uses the spacing of the deck's own meter (about 28), so
  you see more beats and the bars read like before. UTILITY > PHASE METER >
  TYPE 2 still gives the four-box meter instead.

# XDJ Mod Studio v2.1

Day mode, a community gallery, linked decks that share their mods, and fixes
for everything reported on 2.0.2. Thanks to everyone who wrote in on GitHub and
Reddit.

## New

- **Day mode.** Look page > Day mode turns any look, including CDJ-1500X,
  CDJ-3000 and your own design, into a light version: light background, dark
  text, the colours kept, for daylight and bright rooms. On the deck,
  UTILITY > SCREEN LOOK lists every look twice ("1500x" and "1500x day"), so
  you can switch without the computer.
- **Community.** A new tab with looks, colours and screen designs made by other
  XDJ-700 owners: search, filters, a pick of the week, and on every design
  **Use**, **Try in emulator** and **Remix** (opens it in the builder; your
  share keeps the original author's credit). **Share your look** sends yours
  in; every design is checked before it shows up. Only colours and settings are
  shared, never music or anything from your computer.
- **Linked decks share their mod settings.** Change the look, theme, waveform
  colour, hot cue colours, HOT CUE GATE, vinyl brake, phase meter or MODS
  ON/OFF on one XDJ-700 and the other follows. UTILITY > LINKED DECKS turns it
  off. Both decks need the mods.
- **Quick beat-jump taps all land**, including 32 and 64 (GitHub #20). A jump
  the deck can't take yet waits and fires as soon as it can.
- **Check my deck**: next to the version number (USB stick step 1 and update
  file). Reads the deck over the cable without writing anything: firmware
  number, whether the stick reader is on it, whether mods are running.
- **Stems in rekordbox**: Track Builder > "Stems in rekordbox" saves a MIDI
  mapping so the BEAT LOOP pads switch rekordbox's stems when the deck is
  plugged into a laptop running rekordbox (Core plan or higher).

## Fixed

- **Stopping or pulling the USB stick** left the old track's title, BPM, key and
  waveform on the looks. They now go back to the empty screen like the stock
  deck (GitHub #20).
- **"Not Loaded." flashing** at the bottom of the looks when nothing is loaded.
- **RGB showed as 3-BAND** on the big waveform right after loading a track,
  until MENU (GitHub #20).
- **3-band over LINK**: a track from the other deck's stick now shows its
  3-band colours (if that stick had Add 3-band).
- **Titles over LINK** could show the previous track's name.
- **BLUE/THEME** now colours both waveforms; the 3000 look's key no longer
  touches the bottom edge.

## How to update

- **USB stick:** make a new mods file with 2.1 and put it on the stick (the
  looks file now includes the day versions), then switch the deck off and on.
  No new flash needed.
- **Cable:** switch the deck off and on, then install again.
- **Linked decks:** put the same 2.1 files on both, so both share settings.

# XDJ Mod Studio v2.0.2

Fixes for the new screens, and the Windows emulator. Thanks to everyone who
wrote in from GitHub and Reddit.

## Fixed

- **Windows: the emulator starts again.** It stopped with "failed loading SDL3
  library" on every PC: a part it needs was missing from the download. The
  Windows build now checks that the emulator really starts before it is
  released.
- **The knob zooms the waveform in every look**, not only in RGB.
- **UTILITY > WAVEFORM COLOR works in every look**: BLUE, RGB and 3-BAND change
  both waveforms.
- **Tracks from another deck over LINK** no longer show an RGB waveform on top
  and an orange one at the bottom. A track without 3-band data shows RGB on both.
- **Hot cue markers on the overview** show all eight cues in the looks, in their
  own colours.
- **The track's key stays on the screen**, also after browsing. With key shift
  on it shows the key you hear and where it started from, e.g. "G#m (+2 from F#m)".
- **Pressing MENU twice** no longer leaves two pop-ups on top of each other.
- **Message windows** (errors, "Not Loaded") no longer show blue stripes, and the
  red line no longer flickers.
- **Nothing is hidden under the deck's front edge**: the lowest rows of every
  look moved up a little.

## New

- **Change the look on the deck.** UTILITY > SCREEN LOOK, while no track is
  playing. The looks come from XDJMODS/LOOKS.BIN, which the app now writes to
  your stick together with the mods file (and after a cable install, when a
  stick is chosen in Settings).
- **UTILITY > KEY DISPLAY**: keys as notes (F#m) or Camelot (11A) in the looks.
- **PHASE METER TYPE 2** shows as four beat boxes in the looks.

## How to update

- **Cable:** switch the deck off and on, then install again.
- **USB stick:** make a new mods file with 2.0.2 (Mod > USB stick, step 2); it
  also writes the looks file. Switch the deck off and on. No new flash needed.

---

# XDJ Mod Studio v2.0.1

Fixes for the new screens in 2.0. Thanks to the first person who tried the
CDJ-3000 look and wrote in.

## Fixed

- **INFO and MENU on the PERFORM screen.** They did nothing, or left a broken
  pop-up with the old waveform drawn over it that BROWSE got stuck on. PERFORM
  now closes first and the page opens as it should. Holding MENU opens UTILITY
  from there too.
- **The loop is marked on the waveform again**, in orange like on the deck's own
  screen, on the player and on PERFORM. It follows 1/2X, 2X and LOOP IN / OUT.
- **The two CALL pads in BEAT LOOP say 1/2X and 2X while a loop plays**, because
  that is what they do then.
- **Make stems works on libraries that were exported more than once.** rekordbox
  leaves old copies of a track's entry in the library file, and Make stems
  stopped with "4 copies of ... in export.pdb (expected 1)". It now changes only
  the entry that is in use. Nothing on the stick was harmed by the old error.
- **Make stems checks the free space first.** A stems file is about 53 MB per
  minute of music. A full stick used to fail at the very end, without saying why.
- **Mac: the app finds its own updates again.** It was looking for an old file
  name.

## How to update

- **Cable:** switch the deck off and on, then install again.
- **USB stick:** make a new mods file with 2.0.1 and put it on the stick, then
  switch the deck off and on. No new flash needed.
- If you only use Classic, nothing on the deck changed.

## Not checked on a real deck

The screen fixes were checked in the emulator with all seven looks, not on a
real deck yet. The stems fix was checked on a copy of a real library.

---

# XDJ Mod Studio v2.0

**If you use 1.4, please update.** 1.4 can freeze the deck. 2.0 has that fix
and all the others listed below.

## New

- **New screens.** Seven looks for the player and the PERFORM screen: CDJ-1500X,
  CDJ-3000, Club, 2000s Retro, Minimal, Studio and Big Wave. Everything on them
  is live and works by touch, with the mods' tabs built in. "Classic" keeps the
  deck's own screen and stays the default.
- **Every page matches.** BROWSE, TAG LIST, INFO, MENU, SEARCH, UTILITY and TRACK
  FILTER take the look's colours and font too, and so do the deck's messages
  (Not Loaded, EMERGENCY LOOP, error windows). Your own designs get all of these
  pages made for them; the app has a Menus preview.
- **Smoother screen (30 fps, optional).** On the cable route the tick box did
  nothing before. It works now: about 30 pictures a second instead of 20 on a
  real deck.
- **Make your own screen.** Simple: start from a design, then change colours,
  font and parts. Advanced: drag every piece where you want it.
- **Send a look by itself.** "Send to my deck" swaps only the screen, over the
  cable, in about 3 minutes. Looks also go on the USB stick with your mods.
  They do not fit in an update file.
- **A clock** on the looks that have one, when they are sent over the cable.
  (The deck has no clock of its own, so it is blank from a USB stick.)
- **The app is redesigned**, with a light and a dark mode, and the emulator
  shows the look you picked.

## Good to know

- The CDJ-1500X player and PERFORM screens were checked on a real deck. The menu
  pages and the other looks were checked in the emulator with the deck's real
  firmware and every mod on, not on a real deck yet. Try one at home
  before a gig. Switching the deck off and on always brings its own screen back
  (with a stick: take the XDJMODS folder off first).
- **Emulator sound is a beta.** It can stutter on many computers while a track
  plays. This has nothing to do with the sound of your deck.

---

## Fixed since 1.4

- **The deck froze in 1.4**: when a USB stick was inserted after a cable
  install, or after a while of playing (sometimes ending in the emergency
  loop). The new title-bar key mod sat in memory the deck uses as its USB
  folder cache. The deck wipes that memory every time a stick goes in, and
  fills it up as you open more folders. It now sits with the other mods, and
  the installer refuses that memory from now on. Reproduced in the emulator
  with 1.4 and gone with 2.0. If you turned key shift and TOUCH FX off,
  you never had the problem.
- **Big album covers froze the deck** (older versions too, not only 1.4).
  Just highlighting a file that was never exported from rekordbox, with a
  cover bigger than 80x80 inside, made the deck unpack the picture over the
  stems, TOUCH FX and FLAC mods. Those files now show the grey disc instead
  of their cover. Covers from a rekordbox export (80x80) work as before.
- **RGB / 3-BAND waveform staying blue on some tracks** (since 1.1). The deck
  draws a quiet track's overview taller than rekordbox saved it, and our "is
  this really the loaded track?" check took that for another track. In a real
  library of 263 tracks, 69 could stay blue; now none should.
- **Instant stem mute is back.** 1.4 shipped with the old, slow stems module
  by mistake.
- **Phase meter on linked decks.** The orange row now follows the other
  player that is playing, whatever its player number. Before, both rows moved
  when only one deck played, and the orange row could stay empty.
- **Colour waveforms over LINK.** If the deck fetched the colours of the wrong
  track, the big waveform showed that track's shape. Those colours are now
  hidden (blue) unless their length matches the loaded track.

## How to update

- **Cable:** switch the deck off and on, then install again.
- **USB stick:** make a new mods file with 2.0 and put it on the stick, then
  switch the deck off and on. No new flash needed.
- **One stick for two linked decks:** the deck without the stick needs a
  loader update built with 1.4 or newer, flashed once. A new mods file alone
  is not enough if your loader is older.

## Not checked on a real deck

All of this was checked in the emulator, not on a real deck yet. The 30 fps
option is still in, but the first tester saw no difference.

---

# XDJ Mod Studio v1.4

## What's new

- **Mods on a linked deck without a stick.** With two decks on LINK and one
  stick, the deck without a stick now reads the mods file from the other
  deck's stick over LINK. That deck needs the new loader update once (build
  it as 1.18 if UTILITY already shows 1.17).
- **Live key shift and TOUCH FX together.** One audio-chip engine does
  both: set the key on the KEY SHIFT tab, play TOUCH FX on top, and the key
  stays while an effect is held. On the Mods page pick "Both" (the default).
- **The shifted key in the title bar.** While key shift is on, the key at
  the top of the screen shows the new key and the shift (e.g. "G#m +2").
- **Double-tap MASTER TEMPO** to jump straight to the KEY SHIFT tab.
  MASTER TEMPO ends up where it was.
- **TOUCH FX redesigned** to sit on the stock PERFORM layout.
- **FLAC:** searching, needle and hot cues no longer stall on hi-res files
  (the stick was read about 16 times over); faster decoding.
- **Phase meter on LINK:** tracks loaded over LINK get their beat grid,
  movement is smoother, and the orange row follows a linked master.
- **30 fps screen (beta, opt-in):** a tick box on the Mods page.
- **Website patcher:** build an update file in your browser from your own
  official firmware file.

## Fixed

- The KEY SHIFT panel could show the wrong key for a track with no
  analysed key (it read the first letter of the title: "Get Lucky" = G).
  It now shows no key.

## Not tested on a deck yet

Everything above passes in the emulator (the real deck firmware and audio
chip). The LINK loader still needs a check on two real decks, and 30 fps has
never been seen on a deck: if the screen looks wrong, switch the deck off
and on.

## Coming in 1.5

Instant doubles, beat jump arrows on the main screen, needle countdown,
playhead left/centre, hot cue banks of 4, MATCHING, cue comments, echo /
flanger / reverb in TOUCH FX, beat grid editing, artwork in the browse
lists, ALAC.

# XDJ Mod Studio v1.3.2

Another small fix release, on top of 1.3.1.

## What this fixes

- **Firmware flash files with TOUCH FX build again.** Since 1.1, ticking
  TOUCH FX on the Permanent (flash file) page made the build fail, so no
  flash file with TOUCH FX could be made. The space reserved for the effect
  engine's working memory was sized for live key shift, which is bigger,
  and ran just past its limit. Checked: a TOUCH FX + UTILITY flash file now
  builds and boots in the emulator, with the effect engine loaded by the
  deck's own audio-chip start-up. The 1.3.1 code fails the same build.

Only the flash-file route was affected. Cable and USB-stick installs of
TOUCH FX were never affected, and nothing on the deck side changed. If your
mods already work, you don't need to reinstall.

## Still a limit

- **TOUCH FX + stems + UTILITY together don't fit in a flash file** (about
  1.8 KB over the space the firmware has). The app tells you so. Leave one
  of them out, or use the cable / USB-stick route, which has no such limit.
- Everything listed under "What this does NOT fix" in 1.3.1 below is still
  being worked on: linked phase meter, mods on a linked deck with one stick,
  the first-press hot cue pause, and live key shift + TOUCH FX at the same
  time (next, 1.4).

---

# XDJ Mod Studio v1.3.1

A small fix release. If 1.3 works for you apart from stems, this is the
only change.

## What this fixes

- **Make stems and Repair stems work again.** In 1.3 every Make stems and
  every Repair stems files job failed straight away, for MP3s and every
  other format. The new stems code used a maths library (SciPy) that the
  installed Mac and Windows apps don't include. It now uses its own code
  and the results are the same. Checked: the stems file self-test and a
  full MP3 stems build, with that library blocked the way it is in the app.

Nothing on the deck side changed: no need to reinstall the mods if they
already work. Stems files made with 1.3.1 get the instant mute (same as 1.3
was meant to).

## What this does NOT fix (known, still being worked on)

- **Phase meter with two linked decks.** If only the deck with the USB
  stick is playing, both rows move; if only the linked deck plays, one row
  moves. The top row follows the link's MASTER player, and a deck playing
  alone is the master. "Playing alone" and "synced to another playing deck"
  look the same in the data the meter reads, so this needs one more test on
  two real decks before it can be fixed properly.
- **Mods on a linked deck with only one stick.** The USB-stick mods still
  only load on the deck the stick is in. Loading them on the linked deck
  too is built and works in the emulator, but has not been tried on two
  real decks yet, so it is not in this release.
- **Hot cues: short pause on the first press after changing page.** The
  deck loads a cue the first time you press it; after that it is instant.
  A safe way to preload them is still being researched.
- **Live key shift and TOUCH FX at the same time.** Still one or the other
  (they share the same spot on the audio chip). This is the next thing
  being built (planned for 1.4).
- **TOUCH FX showing "FX ENGINE NOT INSTALLED" after a USB-stick install**
  was reported once and could not be reproduced: a fresh 1.3.1 mods file
  installs the engine. If you see it, please send your deck's UTILITY
  version and the app's Activity > Details log.

## Tips

- Beat jump with QUANTIZE on waits for the next beat; switch QUANTIZE off
  for instant jumps.
- Hot cues D-H: tap the HOT CUE tab to page A-C -> D-F -> G-H.

---

# XDJ Mod Studio v1.3

Install the mods again after updating (cable, USB-stick file or a flash).

- **Instant stem mute.** Tapping a stem in PERFORM > STEMS now mutes it
  straight away on most taps (about a second at worst), instead of ~5 s.
  Tested on the deck. It needs stems files made by this version: older ones
  still work, at the old speed, until you repair them (next item).
- **Repair stems files.** Track Builder's stems list shows which files are
  ready for the instant mute; one button repairs older ones in place
  (a few seconds each, same size).
- **PERFORM opens cleanly.** The first PERFORM open after power-on no
  longer shows our tabs and rows for a moment before the deck's own screen.
- **3-BAND never falls back to blue.** A track with no 3-band data (most
  exports until you run Track Builder > Add 3-band) now shows its RGB
  colours under WAVEFORM COLOR 3-BAND, on the overview and the centre
  waveform, instead of stock blue.
- **Phase meter on LINK tracks.** A track loaded from another player over
  LINK now gets its own (blue) row too: the meter reads the beat grid the
  player keeps for the loaded track instead of the USB stick's cache, which
  a LINK track never goes through. Tested in the emulator; LINK loading
  itself can only be tried on decks.
- **Smoother phase meter.** The rows keep moving between the player's
  position updates instead of stepping from one to the next.
- **Hot cue gate explained.** The app now says what UTILITY > HOT CUE GATE
  does: a hot cue plays while you hold the pad and pauses when you let go.

# XDJ Mod Studio v1.2.2

Install the mods again after updating (cable, USB-stick file or a flash).

- **Colour waveforms over Pro DJ Link.** A deck that loads its track from
  the other deck's stick now shows that track's RGB / 3-BAND colours (it
  reads the colour data from the other deck's stick). On the deck with the
  stick, SEARCH or BROWSE can no longer leave another track's colours on
  the loaded track. Installed automatically with RGB / 3-BAND, by cable and
  in the USB-stick file. Contributed by paulposada (PR #18), thank you!
  USB-stick file: the deck without a stick picks up the mods when your
  stick goes in once after power-on; you can take it out again after.
- New, so tested in the emulator only so far (no real two-deck LINK
  test of this exact build yet). If a LINK track stays blue, tell us.

# XDJ Mod Studio v1.2.1

Install the mods again after updating (cable, USB-stick file or a flash).
A fix release for the 1.2 reports.

- **Track filter: the right track loads.** With the filter on, the deck
  loaded the track that sat at that position in the UNFILTERED list
  ("xyz opened as abc"), and it stayed wrong after switching the filter
  off. Fixed: the deck's own sort list now follows the filter and is put
  back afterwards.
- **QUANTIZE works in PERFORM again.** In BEAT JUMP, KEY SHIFT and STEMS
  mode the pads took the whole row, so QUANTIZE and MEMORY/DELETE next to
  it did nothing.
- **Beat jump pads have their background on Windows.** If the first-run
  setup could not open the PERFORM screen, it saved the wrong picture for
  the pads; now it checks it and draws a plain pad instead. Do "Add
  firmware" again, or just update: the check also runs at install time.
- **Phase meter smooth when linked.** The linked deck's beats arrive with
  a little jitter; the meter followed every bit of it. It now locks on.
- **Stems only on your own deck.** A track the other deck played from your
  stick over LINK could get your stem mute too. Only your own player's
  audio is mixed now.
- **Hot cues: going back to A-C no longer makes them slow again.** The
  very first press of a cue the deck has not played yet still takes a
  moment (the deck loads it once).

Beat jump with QUANTIZE on waits for the next beat, so taps faster than
one beat apart can be dropped; every size (1-64) jumps reliably with taps
a beat apart (emulator, 7:35 track). Switch QUANTIZE off for instant jumps.

# XDJ Mod Studio v1.2

Install the mods again after updating (cable, USB-stick file or a flash).

## Track filter (new)

The XDJ-1000MK2's TRACK FILTER, on the 700. Tick **Track filter** on the
Mods page.

- In any track list a small funnel sits at the right end of the list
  header. **Tap** it to switch the filter on or off (the bar then shows how
  many tracks match, e.g. `[48]`); **hold** it for the TRACK FILTER screen.
- Conditions like the 1000MK2: **BPM** ± 0–6 %, **KEY** (related keys),
  **RATING**, **COLOR**, **MY TAG** (AND / OR per column) and **MASTER
  PLAYER** (takes the loaded track's BPM and key). Hold RESET to clear.
- Leave the screen with BACK or the funnel in its title; the list redoes
  itself with the filter.
- BPM / key / rating / colour are saved on the stick (the deck's own
  RBFLTR.DAT), My Tag choices are not -- same as on the 1000MK2.

Tested on the deck. The filter checks itself on every frame: if anything
ever disturbs it, it switches itself off and the deck behaves stock instead
of misbehaving.

## Stems: mute and unmute in about 5 seconds

Muting or unmuting a stem used to take about 30 seconds, because the deck
had that much audio queued up with the old mix. Now it keeps only about
4.5 seconds queued while a STEMS file plays, so a mute or unmute is heard
in about 5 seconds, cleanly (no crackle). Tested on the deck. Instant
mute is still being worked on.

## Hot cues: all eight on the waveform

The overview waveform shows markers for all eight cues A-H, each in its own
colour, on every hot cue page. UTILITY has a new row **HOT CUE COLORS**:
`8 COLORS` (default), `A-C STOCK` (A-C in the deck's colour) or `ALL
STOCK`. Emulator-tested; installed on the deck but not checked by eye yet.

# XDJ Mod Studio v1.1.2

Install the mods again after updating (cable, USB-stick file or a flash).

## Hot cues D–H

- **You can see the cue you have just recorded.** While the deck was in
  record mode all three strips were red, so a pad you had just recorded on
  still looked empty until you left the mode — the cue really was stored, it
  just could not be seen. Now the pads that hold nothing go red ("touch here
  to record") and a pad that holds a cue keeps its green set strip, so the cue
  shows up the moment you record it.

Emulator-tested only: the deck was off USB when this build went out, so this
one change has not been run on hardware yet. Everything else is the 1.1.1
build that was checked on the deck.

# XDJ Mod Studio v1.1.1

Install the mods again after updating (cable, USB-stick file or a flash).

## Hot cues D–H

- **The A–C pads stay on screen now.** Coming back from D–F or G–H could
  leave the empty paged pads showing even though the cues were still there
  (your deck does not redraw that row by itself). The mod repaints it once,
  on the way back.
- **No pause on the first press.** Paging back marked all three pads "load
  me", so the first press re-cued the track. Now only a pad you actually
  used on the other page is reloaded; the others keep what they had.
- **REC is the deck's own record mode.** Touching REC puts the deck in its
  record mode (the top strip of the three pads turns red) and stores nothing
  by itself; touch a pad to record that pad at the playhead; touch REC again
  to leave. That also fixes "touch REC and swipe
  set a D cue by itself" — a swipe that starts on REC now pages instead.
- **The spare pad on the G–H page shows a dash.** That page holds only two
  cues, so the third pad used to come out as a completely blank face.
- **Only the top strip turns red while recording**, the way the pads show
  it on A–C, and the pad letters stay white — they were going red along with
  the strip. The strip itself is red, not orange: its shading was being taken
  out of the wrong colour field, so the lower rows came out orange.

## Waveforms

- **LINK tracks stay blue.** A track loaded over Pro DJ Link has no colour
  data of its own, so the deck drew it from the palettes the theme
  rewrites — the waveforms came out in the theme colour. With RGB or 3-BAND
  selected the fallback is the deck's blue again; only BLUE/THEME follows
  the theme, which is what that label promises.

## App

- **The cable install says what it is.** Before it runs, and again when it
  finishes, the log says that the mods go into the deck's memory only, that
  the deck must stay switched on, and where to look (hold MENU › UTILITY,
  scroll to the end; PERFORM for the pads and TOUCH FX; UTILITY › THEME).
  The activity note ends with "Installed -- leave the deck switched on"
  instead of "Finished".
- **USB-stick page:** step 2 now says that a deck still showing **1.15** in
  UTILITY ignores the mods file completely — that is what step 1 (or "Send
  the loader over the cable") is for. A deck with the reader shows 1.16 or
  higher.

## Tested how

- Emulator gates: `hcpad_test`, `hotcue8_repaint_test`, `hotcue8_test`,
  `hotcue8_browse_test`, `hotcue8_jump_emu`, `touchfx_hc_test`,
  `theme_wave_test` (LINK stays stock blue), `cw_unit_test` (theme tint on,
  LINK fallback stock).
- The two new hot-cue modules were installed on a real XDJ-700 and read
  back byte for byte before the tap check; the deck result is recorded in
  `docs/HOTCUE8_GRID.md` §10.

# XDJ Mod Studio v1.1

Install the mods again after updating (cable, USB-stick file or a flash).

## Hot cues D–H work like A–C

- **Paging:** tap the HOT CUE tab, or swipe across the pads, to go
  A–C → D–F → G–H. The old 8-pad grid is gone.
- **Playing:** D–H play D–H. This fixes "D–H play A, B, C" and playback
  stopping after a D–H jump.
- **Recording:** a tap on an empty pad, or REC, records one cue at the
  playhead. One press = one cue (the panel's double presses no longer make
  three).
- **Looks:** empty D–H pads show the grey "ready" strip like stock. Pads
  with a cue light up green.
- **Overview markers:** the cue labels on the bottom waveform read D E F /
  G H on those pages.

## Touch FX

- **Pitch:** pad X = ±11 semitones; tempo and waveform stay put.
- **Roll:** uses the deck's own beat loop, 1/2 to 4 beats following your
  finger, and lets go when you lift.
- **MASTER TEMPO:** opening Touch FX turns it on (the effects need it).
- **Opening:** the TOUCH FX tab opens on a clean tap only. A swipe along
  the tabs no longer opens it.
- **Fast swipes:** the panel no longer repaints itself every frame while a
  track plays. This is the likely cause of the "fast swipes freeze it"
  report.
- **Hot cue letters** no longer show through the panel.
- **USB button:** the deck's own USB button no longer pokes out under the
  STEMS tab.

## Waveforms and themes

- **Theme colours:** the blue waveforms (overview, centre, PERFORM strip)
  and the 3-band colours now follow the deck theme. UTILITY > WAVEFORM COLOR
  shows this as BLUE/THEME.
- **Colours always match the track:** colour waveforms no longer borrow
  another track's colours, for example after a LINK load. If the deck
  doesn't have the loaded track's colour data, it shows blue instead.
- **Light theme:**
  - no more dotted button edges;
  - readable selected rows and pressed buttons;
  - switching away from LIGHT leaves no light icons behind.

## App

- **3-band warning:** choosing 3-BAND tells you how many tracks on your
  stick still need "Add 3-band" (without it the deck draws blue).
- **USB-stick page:** has its own Version number box. The deck only takes a
  higher number than UTILITY shows, so use 1.17 if it says 1.16.

## Stems

Unchanged: a mute is heard about 30 s after the tap. A faster mute is still
being tested on the deck and is not in this release.

## Tested how

- **On a real XDJ-700:** waveform theme colours, D–F marker labels, REC on
  D–F, Touch FX panel and tabs, Touch FX Pitch and Roll.
- **Emulator only so far:**
  - the green "cue set" strip on D–H pads;
  - the USB-button corner;
  - the same-track colour check;
  - the light theme fixes.

  Please report anything that looks or sounds wrong.

# XDJ Mod Studio v1.0.9.2

App-only update: nothing on the deck changes, and you do not need to install
the mods again.

- **"Write mods file to the USB stick" still sat at 2 % for some Windows
  users, with nothing under Details.** We can't reproduce it on our machines
  yet, so this version makes the job report exactly where it is: the log now
  shows each program the app starts (with its process number), a line every
  2 minutes if that program stays silent, and when it finishes. If your job
  still stops, open **Details** under it in Activity and send a screenshot:
  it will now say which step is waiting.
- **Activity: "Details" closed again as soon as you opened it** (GitHub #13).
  The list refreshes every second and every refresh folded it shut. Opened
  details now stay open, at the place you scrolled to.
- **Activity: the timer kept counting after a job had finished or failed**
  (GitHub #14). It now stops, and a failed job says "failed after ...".
- Same deck code as 1.0.9.

# XDJ Mod Studio v1.0.9.1

App-only update: nothing on the deck changes, and you do not need to install
the mods again.

- **"Write mods file to the USB stick" could sit at 2 % forever (Windows).**
  The app makes the mods file by running the install on a built-in emulated
  deck. It waited for that emulated deck to start with no time limit and
  without saying anything, so a slow start looked exactly like a freeze. It
  also only read the first line the emulated deck printed; on Windows the
  rest could fill up and stop it for good. Now:
  - the job says what it is doing ("starting the emulated deck...", then
    every 30 s while it loads, then "ready");
  - everything the emulated deck prints is read and shown under **Details**;
  - it gives up after 10 minutes with the reason, instead of hanging;
  - the progress bar moves through the install step by step and names the
    step, instead of staying at 2 % with "a few seconds left".
  If it still stops, open **Details** under the job in Activity and send what
  it says.
- Same deck code as 1.0.9.

# XDJ Mod Studio v1.0.9

Install the mods again after updating (cable, USB-stick file or a flash).

- **Hot cues: the A-H view was empty on real rekordbox sticks.** Cues A-C
  showed and worked on the normal row, but the 8-pad view drew eight empty
  pads and D-H were never picked up from the track. The mod recognised a
  "set" cue by a value that only its own test tracks produced; rekordbox
  writes cues slightly differently, so on a real export no cue ever counted
  as set. It now accepts any set cue, and cues it writes itself (pages D-F
  and G-H, cues set on the deck) use the same value the deck used for that
  track's A-C. Checked in the emulator with cues written the way rekordbox
  writes them: the old code fails exactly like the reports, the new code
  shows and recalls all eight.
- **Phase meter: the beat ruler could stand still while the track played.**
  The meter read the track position through the processor's cache, and on a
  real deck that copy can go stale, so the ticks stayed in the same place
  while the time kept running. It now reads the position directly. The same
  correction is in the hot cue code, which uses that position when you set a
  cue D-H on the deck.
- New for bug reports: `tools/hotcue_probe.py` (read-only) prints how your
  deck stores the loaded track's hot cues.
- Both fixes are deck code and have been tested in the emulator, not yet on
  a real deck. The phase meter fault cannot be reproduced in the emulator at
  all (it has no cache), so that one rests on the cause being understood.
- Same deck code as 1.0.8 otherwise.

# XDJ Mod Studio v1.0.8

Install the mods again after updating (cable, USB-stick file or a flash).
If you use Touch FX, update: this fixes a fault that could make the deck
put out loud noise.

- **Touch FX Filter could turn into full-volume noise.** With the finger
  at the far right of the pad (filter fully open) and the resonance low,
  the filter went unstable: loud noise on both channels instead of music.
  On a deck that noise goes into the part of the audio chip that handles
  Master Tempo, and can leave the audio stuck until a restart. Every
  earlier Touch FX version has this. The filter now stays stable over the
  whole pad and resets itself if it ever runs away. Checked in the
  emulator with the real audio-chip program: the old engine gives
  full-scale noise in that corner, the new one plays at normal level;
  Crush and Gate are unchanged.
- **Touch FX install files are one consistent set again.** The cable
  installer carried a slightly older copy of the effects engine than the
  flash and USB-stick routes; all three now carry the same, fixed engine.
- Same deck code as 1.0.7 otherwise. The fix has been tested in the
  emulator, not yet on a real deck.

# XDJ Mod Studio v1.0.7

Install the mods again after updating (cable, USB-stick file or a flash).

- **Touch FX installs again.** Since 1.0.2 every Touch FX install from the
  app stopped with "the delay line has not been proved free" (or "no
  build/fx/ring.txt"): a safety check meant for the upcoming Echo and
  Flanger effects ran against the shipped engine too. The shipped engine
  (Filter, Crush, Gate) never uses that memory (checked in its code), and
  the app now ships the file that says so.
- **Touch FX and 8 hot cues together.** With 8 hot cues installed (the
  default), the Touch FX screen then stopped with "unknown touch hook".
  It now chains in front of the hot-cue view. Proven in the emulator with
  both installed: drag, effects, depth, hold and the tabs all work. The
  panel's crosshair lands one screen frame later than without the hot-cue
  view; the sound follows your finger immediately either way.
- **USB-stick loader build: clearer when it fails.** The loader update
  checks itself in the emulator, including that the mods file on your
  stick applies at mount. That check now gives the loader up to three
  times longer, and says exactly where it stopped. If only the mods file
  on the stick failed, the app says so: write the mods file again with
  this version, then build the loader update again.
- Same deck code as 1.0.6 otherwise. Nothing here has been run on a real
  deck yet.

# XDJ Mod Studio v1.0.6

Deck code: install the mods again after updating (cable, USB-stick file or
a flash) for this to reach your deck.

- **Hot cues no longer jump to another track's cue.** With a track loaded,
  a hot cue could play a DIFFERENT track's cue at the same letter (C on
  track Y jumps to track X's C), and some tracks seemed to "dominate". The
  deck keeps one buffer for a stick's track analysis, and BROWSE fills it
  with whatever track the cursor is on when it shows that track's details.
  The PERFORM hot-cue pages and the 8-pad view re-read that buffer every
  time you tapped HOT CUE or changed page, so after browsing they could copy
  the browsed track's A–C onto your pads. The "dominant" track was simply
  the one the cursor last stopped on. That is also why the pads could show
  A–C lit while the waveform preview only had B.
  Now the pads keep the deck's own A–C exactly as the deck loaded them, and
  take D–H from that buffer once per track, only after checking it belongs to
  the loaded track. Proven in the emulator by overwriting the buffer the way
  browsing does (`tools/hotcue8_browse_test.py`): 1.0.5 fails it exactly as
  reported, 1.0.6 passes. Not yet confirmed on a real deck.
- If the deck's own A–C never match that buffer for a track (for example
  with the stock setting that carries the previous track's hot cues over),
  that track's D–H pads stay empty rather than playing a wrong cue.
- **Live Key Shift in the USB-stick mods file on Windows** (GitHub #11):
  not fixed yet. The recording stops at the key-shift step on one Windows
  PC and the same recording passes on a Mac. The installer now waits longer
  on a slow PC and reports how long the step took, so the next log can show
  why. Until then, untick Live Key Shift for the stick file on Windows.
- Not in this release: D–H markers on the waveform preview (the deck draws
  those itself and only knows three hot cues).

# XDJ Mod Studio v1.0.5

This one carries deck code, so the phase-meter fix only reaches a deck after
you install again (cable session, USB-stick pack, or a flash).

- **Phase meter, Type 1: the bottom row works on a linked deck.** On the
  second player of a Link pair it drew the orange MASTER CLOCK row and left
  its own blue beat row a flat line. The meter asked the deck for the beat
  grid once, when the track's overview appeared; a track served over Pro DJ
  Link gets its analysis later than that, so the single look found nothing
  and the row stayed empty for the whole track (the master row kept working
  because it only needs the Link bars and the clock, which is why the two
  rows disagreed). It now asks again until a grid exists. Proven in the
  emulator both ways: the old one-shot code reads 0 beats before and 0 after
  the grid lands; the fixed code reads 0 then 1000. Not yet confirmed on a
  real deck.
- **Hot cues D–H from a real rekordbox export** (GitHub #6). On 1.0.4 the
  8-pad view showed D–H empty, and on pages 2/3 the pads played A–C again.
  The cause is most likely the export layout: the nexus 2 players added an
  extended cue list (in the `.EXT` file) because the old list in the `.DAT`
  file was made for three hot cues, so D–H can sit only in the extended
  one. That matches the report exactly, but no real export with D–H was
  available to check. The deck loads both lists into memory; our pads only
  looked in the old one. They now fall back to the extended list. Our
  emulator test had put all eight cues into the `.DAT` file, which is why it
  passed. Proven in the emulator with a rekordbox-style track (A–C in `.DAT`,
  A–H in `.EXT`): the 1.0.4 code fails it exactly as reported (D plays cue
  A), the fixed code passes, and the old all-in-`.DAT` layout still passes.
  Lexicon and VirtualDJ exports should behave the same if they follow
  rekordbox's layout; not checked. Not yet confirmed on a real deck. Deck
  code: install the mods again.
- **Track Builder's hot-cue editor no longer deletes D–H.** It read cues
  from the old list only, then rewrote both lists from what it read, so
  setting or clearing any cue on a real export wiped D–H (and B, C) from the
  `.EXT` file. It now reads both, and it keeps rekordbox's own entries (cue
  colours, comments) for every cue you do not change. The **A–H** tag in the
  track list counts the extended list too, so it now shows on real exports.
- **The loader update takes the version number you type.** The one-time
  loader update for the USB-stick method was stamped 1.16 whatever the
  field said, so on a deck already reporting 1.16 the updater had nothing
  newer to install: the loader never landed, and the stick's
  `XDJMODS/PACK.BIN` was then never read. It now uses the Version number
  field like the full build. The deck only accepts a number higher than the
  one it shows; stock is 1.15 and every modded flash so far reports 1.16.
- **Windows: writing the mods file to a USB stick works** (GitHub issue #9).
  It stopped at about 2 % with `module 'socket' has no attribute
  'AF_UNIX'`: the app records the install on an emulated deck and talked to
  it over a Unix socket, which Python on Windows does not have. On Windows
  it now uses a local loopback connection instead (nothing outside your PC
  can reach it); macOS is unchanged. The Windows path was checked on a Mac
  by forcing it: the file it records leaves exactly the same bytes in the
  deck as the normal one (the only differences are 4-byte self-test writes
  of zero into memory that is already zero).
- **Windows: the emulator starts on more PCs** (GitHub issue #10, QEMU exit
  code 3221225501 with both firmware choices). That code is "illegal
  instruction": the Windows build compiled the emulated audio chip for the
  build server's own processor, so it used instructions many desktop CPUs
  do not have. It is now built for any x86-64 PC from roughly 2009 on.
  This fix is in the Windows build only and has not been run on the
  reporter's PC yet.
- **USB-stick loader: reads the mods file safely on the real deck.** After
  every 2 KB read from the stick the loader threw away the processor's
  cache lines for that buffer. If the deck's file system copies part of a
  read with the CPU instead of by DMA, that discarded the data it had just
  read, and the file looked damaged ("refused") or stopped part-way. The
  emulator has no such cache, so every test passed regardless. The loader
  now reads the stick exactly like live stems does, which is proven on a
  real deck. **The loader is in the flash, so this needs the loader update
  built again from 1.0.5** (or the loader sent over the cable again).
- **`ld_probe.py` reports a flashed loader correctly.** It looked up the
  loader's state at the address of the copy this computer last built, and
  checked the wrong word to decide whether the loader was armed, so on a deck
  carrying an older loader it could say "never ran" or "not armed" when both
  were fine. It now reads both from the loader on the deck, and says which
  of "damaged file", "not a mods file" or "deck not stock" stopped it.
- **Windows: UTILITY › PHASE METER TYPE writes to the right place again.**
  The UTILITY rows carry the phase meter's memory addresses, and the Windows
  copy had not been rebuilt since 1.0 while the meter moved in 1.0.4, so that
  row changed a byte inside the meter's working area instead of its mode.
  1.0.5 ships UTILITY rebuilt against its own meter, the same bytes on Mac
  and Windows.
- **Settings still reset when the deck is switched off** (unchanged):
  `[MODS]`, `[WAVEFORM]`, `[THEME]`, `[HOT CUE]` and `[VINYL BRAKE]` are live
  switches in deck memory. Bake the defaults you want into the flash, or set
  them again after power-on.
- Also here: packaging refuses a deck module that is older than its source
  (one had silently shipped stale), and the phase-meter installer refuses to
  run if any of its globals would sit outside the memory region it reserves.

# Confirmed on a real deck (2026-11-06)

No update needed for any of this — it is the build you already have, now
checked on hardware:

- **8 hot cues work:** pages A–C / D–F / G–H page correctly, and a cue can be
  set from an empty pad while the track plays. Page by **tapping** the HOT CUE
  tab; swiping across the pads does not page there (swiping is for BEAT JUMP).
- **Phase meter works:** it follows the playing track, and the master row
  shows on a second linked deck.
- **Vinyl brake length and FLAC playback** were confirmed the same day (the
  brake really does change the stop, and a FLAC file lists, loads and plays).

# XDJ Mod Studio v1.0.4

Nothing needs re-flashing. The phase meter and hot cue fixes are deck code:
install the mods again (cable or USB stick) to get them.

- **Make stems works again on MP3, M4A and FLAC tracks.** Since 1.0.2 it
  separated the track and then failed with "stick has exportLibrary.db".
  rekordbox 7.2.11 and later writes that second library database
  (OneLibrary) next to `export.pdb`, so almost every recent stick has one,
  and the app refused to change a stick it couldn't fully update. It now
  updates the track in both databases (path, file name, size, type, audio
  details and analysis folder), so the stems version shows in ARTIST /
  TRACK on the XDJ-700 and in anything that reads OneLibrary. The original
  file stays on the stick as `.pre-stems`, and both databases keep a
  `.bak-pre-stems` copy from before the first replacement. WAV and AIFF
  tracks were not affected.
- If something goes wrong partway, both databases, the analysis folder and
  the audio file are put back exactly as they were.
- **Phase meter on linked decks: the upper (master) row draws again.**
  On the deck that is not the master, only the lower row showed. The meter
  only drew the master row when both decks' beat counters agreed, and on
  that deck they never do. It now follows each deck's beat on its own.
  Reinstall the mods to get it (this one is deck code, not just the app).
- **Hot cues D–H play D–H.** On pages 2 and 3, pressing D played A (E
  played B, and so on). The pads play from two tables inside the deck that
  paging didn't update; it does now. The paged pads also no longer show
  half of the old letter and loop icon underneath. Reinstall the mods to
  get it.
- **Windows: the Choose buttons open a folder or file dialog.** Before,
  they only asked you to type the path.

Checked in the emulator; the two deck fixes have not been tried on a real
deck yet.

# XDJ Mod Studio v1.0.3 (app update)

App-only: nothing on the deck changes, nothing needs re-flashing.

- **Windows: the emulator starts and the cable install gets past "Perform
  Pads" again.** Both could stop with "index 0 is out of bounds for axis 0
  with size 0" (with or without mods ticked). First-run setup could save a
  PERFORM screen with no pad numbers on it, and building the PERFORM pad
  font from that screen crashed. The font now falls back to a system font
  in that case, so you don't need to run setup again, and setup now taps
  PERFORM again until the pads are really on screen.
- **Stems wording corrected:** BROWSE › FOLDER does open on a real deck, but
  it doesn't show the `Contents` folder where a stems copy sits, so the
  advice is unchanged: let **Make stems** replace the track.

# XDJ Mod Studio v1.0.2 (app update)

App-only: nothing on the deck changes, nothing needs re-flashing.

- **Stems replacement actually runs now.** 1.0.1 shipped the code that
  replaces an MP3, M4A or FLAC track with its stems version (keeping the
  library row, cues and waveform) but not the database package it imports,
  so that step stopped with an error. The package is in the app bundle now,
  and the build refuses to finish if it is missing again.
- **"Make the whole set" and the OneLibrary converter** used the same
  package, so they hit the same error in 1.0.1. Both are fixed by the same
  change.
- **BROWSE › FOLDER: corrected on hardware.** The knob does open FOLDER on a
  real deck (checked 2026-11-07) and lists the folders at the root of the
  stick; our emulator said it did not, and the emulator was wrong. It does
  not list `Contents`, where the tracks — and any `Title (STEMS).wav` beside
  them — live, and SEARCH searches the rekordbox database only, so a file
  that exists only beside a track still cannot be found there. Every place
  in the app tells you that now.
- **Honest limit:** replacing an MP3 in place keeps the cues and waveform in
  the database, but nobody has played a replaced MP3 on a deck yet. The
  original is kept as `…pre-stems`, so undo is a rename — check the track
  once before you delete that backup.

# For 1.1 (not released yet)

- **All eight hot cues on one screen.** In PERFORM, tap the HOT CUE tab and the
  stock A B C REC CALL row becomes eight pads A–H: set cues get a green strip,
  empty ones stay dark, and holding a pad plays that cue. Tap again for the
  stock row; swiping the tab still pages A-C / D-F / G-H (which is how D–H get
  set on the deck). Emulator-passed (`tools/hotcue8_test.py`, which presses E and
  the pad over the old REC spot and checks the borrowed slot is put back); it
  has not been run on a deck yet.

- **The 1.0.1 macOS download could refuse to open, or be called "damaged".**
  The cause was the archive, not the app: it was made with `zip -r`, which
  stored 2,468 macOS AppleDouble sidecars (`._Info.plist`, `._Contents`, …)
  inside the app bundle. The code signature covers the bundle's file list, so
  those extra files break the seal — `codesign --verify` says "a sealed
  resource is missing or invalid", and macOS shows that to the user as a
  damaged app. Proven both ways: deleting only the sidecars makes the
  untouched app verify, and re-adding them breaks it again.

  App zips are now built by `tools/make_app_zip.sh`, which strips the
  sidecars, re-seals the signature, zips with `ditto` (no HFS metadata) and
  then proves the result: it extracts the archive fresh, verifies the seal
  strictly, rejects any sidecar that came back and refuses if a single file
  is missing. Its `--verify` mode checks an existing archive: it rejects the
  1.0.1 and 1.0 zips as shipped, passes the re-cut one, and catches a
  deliberately damaged bundle (one file deleted) with the seal check.

  **Correction, 2026-11-07: the re-cut zip must not be published.** It was
  built from the copy in `dist/`, which turned out to be an OLDER 1.0.1 build
  than the one users downloaded (`studio/app.pyc` dated Nov 4 22:14, without
  `tools/stems_replace`), not a newer one. The signature/sidecar proof above
  still holds, but the artefact was not the shipped app, and it lacks the
  stems replacement. A 1.0.2 archive has to come from a fresh build, and both
  `tools/build_studio.sh` and `tools/make_app_zip.sh` now refuse a bundle that
  is missing files the app loads at runtime (`tools/app_bundle_check.py`).

# XDJ Mod Studio v1.0.1 (app update)

App-only: nothing on the deck changes and nothing needs re-flashing.

- **Back to stock.** Advanced now has a `Back to stock (no mods)` build. It
  makes a stock firmware file numbered higher than what the deck reports, so
  the deck accepts it as an update. Until now the advice was "flash the
  official 1.15 file", and a deck carrying a modded file can refuse that as
  an older version.
- **Choose the update-file version number.** The Advanced page takes the
  version the file will report, and refuses anything lower than 1.15.
- **Touch FX in the update file.** Pick Key Shift or Touch FX when baking
  (they share one slot in the audio chip). Touch FX is the biggest extra, so
  the build needs the phase meter or 8 hot cues left out; the app now says
  that instead of just failing.
- Corrected wording about going back to stock in the app, the READ ME that
  ships with the update file, and these notes.
- The Windows read-me now states that emulator sound works there too.

# XDJ Mod Studio v1.0 (XDJ-700, firmware 1.15)

Open-source mods for the Pioneer DJ XDJ-700, loaded into the deck's memory
over USB. **Recommended: flash the small stick loader once**, then carry the
mods on your normal rekordbox stick — the deck reads XDJMODS/PACK.BIN at
every mount, and a stick without it leaves the deck stock. That update changes
9 bytes of Pioneer's file and boots correctly in the emulator with and without
a pack, but it has **not** been through a real deck flash yet: keep the
official 1.15 file to hand before you start — it can go back on the same stick
afterwards, so one stick is enough. You do not have to flash
at all to try this: the app can send the same loader into the deck's memory
over the cable in a few seconds, and the stick then works until you power the
deck off. After that one update the deck never needs the computer again. If
you want zero risk,
use the cable instead — nothing is written, and **switch the deck off and on
and it is stock again.** You need your own official XDJ-700 v1.15 update file
(from Pioneer DJ's support site); the app checks it and builds everything from
it. Every route that writes firmware shows 1.16 in UTILITY. To go back to
stock use the app's **Back to stock** build, which gives the deck a stock
file numbered higher than it reports; Pioneer's own 1.15 file can be
refused as a downgrade, so keep it but do not rely on it.

Apple Silicon Mac, macOS 14 or newer (Windows build: see the README inside
the Windows zip). First launch: right-click the app → Open.

## What changed in 1.0
- **The emulator's sound no longer speeds up and drags.** The emulated audio
  chip was being told to run at a clock faster than the Mac could deliver, so
  it fell seconds behind and then dumped the backlog in one burst — heard as
  a sudden speed-up, then a crawl, then a stutter. It now drops that clock to
  what the machine can actually deliver and climbs back when there is spare
  capacity, and the audio output is paced by the deck's own clock, so pitch
  and tempo do not change. Measured with a track playing on an M5: no gaps,
  no dropped frames, pitch correction sitting at zero.
- **Mods can come off your USB stick.** Two ways: send the loader into the
  deck's memory over the cable (a few seconds, nothing written, gone at
  power-off), or build a loader-only update file that the deck keeps. Either
  way the loader replays `XDJMODS/PACK.BIN` at every stick mount. A stick
  with no pack leaves the deck stock, so one stick can carry the mods for
  several decks and a stock stick is still a stock deck.
- **Centre RGB waveform fixed on longer tracks.** The colour data's entry
  count was read as 16 bits, so on any track past 7 min 17 s the count
  wrapped and the centre waveform fell back to stock blue part-way through
  the track (jumping back to a cue made it RGB again — that was this bug).
  Waveform exports that use a colour rate other than 150 entries/s are now
  scaled to the deck's grid instead of drawing off the beat.
- **Hot cue pages D–F / G–H.** Paging now also reads letter-coded cue
  entries and larger cue lists (newer rekordbox exports), and Track
  Builder shows an **A–H** tag on every track whose exported analysis
  carries 4+ hot cues. If the pages don't appear on a track, its analysis
  on the stick predates the cues: set them in rekordbox and export the
  stick again — cues set after an export never reach the deck.
- **Pick only the PERFORM features you use.** Live Stems now has its own
  tick box in the app, and the deck's PERFORM screen only draws the KEY
  SHIFT and STEMS tabs when those mods are actually installed. Untick
  both and you keep just HOT CUE + BEAT JUMP, with no dead tabs. The same
  choice applies to the Permanent (UPD) tab's extras.
- **The stems list works.** The app's "stems files" section looked for an
  older file format only, so it stayed empty even after a successful
  build; it now lists your `Title (STEMS).wav` files with their size.
  And to be clear about the deck: stems files are **not** in the
  rekordbox export. BROWSE › FOLDER does open on a deck (hardware,
  2026-11-07 — the emulator said otherwise and was wrong), but it lists
  only folders at the root of the stick, not `Contents` where a sidecar
  sits, and SEARCH only covers the database. Replacement is the supported
  way: the track itself becomes the stems version and stays under
  ARTIST / TRACK with its cues.
  PERFORM › STEMS mutes vocals / drums / bass / other.
- **Light mode.** In the app (Settings › Appearance: System, Light, Dark)
  and on the deck (UTILITY › THEME › LIGHT). The deck light theme is an
  early preview: it has been tested in the emulator, not on a real deck
  yet; power-cycle to leave it.

## Known issues (not in 1.0)
- **Pro DJ Link:** waveform colours and hot-cue pages only work on the deck
  that holds the USB stick; a deck loading the track over Link from the other
  player stays stock (it never sees the analysis data our mods read).
  **The phase meter's master (orange) row is not affected** — it is proven
  working with a second deck linked (2026-11-06).
- **3-band waveforms need the data:** 3-BAND in UTILITY › WAVEFORM COLOR
  only draws on tracks whose analysis carries the 3-band section — Track
  Builder › Add 3-band writes it (the list shows Ready / In rekordbox /
  Missing per track). On tracks without it the deck falls back to blue —
  that is the "selecting 3-band shows blue" some of you saw, not a broken
  setting. RGB needs the colour data your rekordbox export already has.
- **Hot cues E–H set on the deck:** pages D–F / G–H play cues made in
  rekordbox; setting them on the deck comes later.
- **Track filter:** not in 1.0, and it is not a hidden setting — the
  XDJ-700's firmware contains no filter code at all (no FILTER, no FLTR, no
  RBFLTR anywhere in its 18.6 MB), so there is nothing to switch on. It has
  to be built in the browse menu; it is the first item for 1.1.
- **Mods on a stick are emulator-tested only so far.** Nobody has mounted a
  pack-bearing stick on a real deck yet.
- **Emulator on a heavily loaded Mac:** the audio chip drops to a lower
  clock to keep time, so a busy machine can give a brief gap now and then.
  It no longer speeds up or drags. Windows is still slower than real time.
- **Windows is out of beta.** The Windows app builds from the same source as
  the Mac one, runs the same checks on every build, and has had mods installed
  on a real deck from Windows (the PERFORM pads font bug that broke the first
  Windows installer, `AssertionError: 2802`, was fixed in 0.9.6).
- **Live key shift** stays beta and is **on by default** (untick it on the
  Mods page if you would rather leave it out). It needs MASTER TEMPO on — with MT off the tab says MT OFF and
  does nothing (that is by design: without MT the deck resamples, and a
  key change would also change tempo). One tester's "freeze + file
  corrupted" report is still being looked into; if you hit it, send the
  track's file type and whether it was loaded over Pro DJ Link.

## What changed in 0.99
- **Emulator about 3× faster while playing** (the audio chip now runs on
  its own processor core, and much more of the deck's hardware is
  emulated directly instead of through slower code). Mod testing still
  uses the exact, slower mode.
- **New app layout.** Home → **Mod** → pick how the mods get onto your
  deck: quick install over the USB cable (nothing flashed), a permanent
  firmware file (UPD), or — coming soon — a mods file on your USB stick.
  Theme Builder, Track Builder and the emulator stay in the top bar.
- **Simpler Mods page.** Just tick what to install. Waveform style, theme,
  vinyl brake length and hot cue gate are chosen on the deck (hold MENU ›
  UTILITY).
- **FLAC no longer freezes the deck.** (Deck-confirmed 2026-11-06: a FLAC
  file lists, loads and plays on the deck.) Two bugs: the FLAC decoder needed
  more working memory than the deck's track-loading task has (it now runs
  on its own), and hi-res FLAC (88.2–192 kHz) was handed raw to the deck.
  Hi-res FLAC now plays (converted to 44.1/48 kHz, which is what the
  XDJ-700 plays), and any FLAC that still can't play shows as unplayable
  instead of freezing. Verified in the emulator with the real audio chip.
- **FLAC is only installed when you need it** — ticked automatically when
  your stick has .flac files — and the Opus decoder only when it has .opus
  files: a FLAC-only install is about 3× smaller and much faster.
- **Phase meter fixed:** it read the track *length* instead of the
  position on real decks (beats stood still); it now reads the live
  position (measured on a real deck), shows on the PERFORM screen too,
  keeps the stock "Bars" meter from painting over it when a linked deck
  is master, and stays out of the MENU popup.
- **Linked decks: a freeze fixed.** With a second deck playing a track
  from this deck's stick over Pro DJ Link, the phase meter could read
  track data while the link was rewriting it and freeze the deck. All mods
  that read that data (phase meter, colour waveforms, 8 hot cues) now
  check it first. Tested on two linked decks: no freeze.
- **Live key shift v3:** fixes two bugs that put a buzz on the sound
  while shifted (it misread the samples just before each block and could
  read past the valid ones) — the likely cause of the right-channel noise
  on AIFF tracks. Still beta, now on by default.
- **Faster, honest install:** the time estimate only counts down.
- **Two decks on one computer:** the installer now talks to exactly one
  deck and refuses to start with two connected (before, an install could
  end up split across both players). Plug in one deck at a time.
- **"Waveform colours only" UPD preset** now includes the big centre
  waveform too.
- **All mod settings now live in UTILITY** (hold MENU, scroll to the end):
  MODS, WAVEFORM COLOR, VINYL BRAKE LENGTH, HOT CUE GATE, THEME. The
  BROWSE › MENU › MY SETTINGS popup is stock again — it only held 7 rows,
  so on a linked deck one mod row always went missing.

## What changed in 0.9.8
- **Phase meter on the PERFORM screen too.** It used to show only on the
  main screen; on PERFORM you got the stock 4-beat boxes. The same meter
  now draws there (same spot as the stock boxes), checked in the emulator
  against the beat grid tick by tick.
- **Mod settings in UTILITY.** Hold MENU and scroll to the end of the
  deck's own UTILITY list: MODS, WAVEFORM COLOR, VINYL BRAKE LENGTH, HOT
  CUE GATE and THEME, changed like any stock setting (push, turn, push).
  UTILITY scrolls, so every row is there on every deck — the MY SETTINGS
  popup only holds 7 rows, and with Pro DJ Link the deck adds its own
  [BACKGROUND COLOR] row there, which is why the Hot Cue Gate row went
  missing on a linked player. The MY SETTINGS rows stay exactly as before
  (only on a linked deck, where the popup can't fit them all, it now
  leaves out [THEME] instead of [HOT CUE]); both menus change the same
  settings. The Permanent (UPD) tab can bake the UTILITY rows in too
  (tick box "Mod settings in UTILITY", on by default and in the presets).
- **BEAT JUMP pads let go properly.** After a tap the deck's touch handler
  sometimes stopped before our pad released its button signal, so the
  jump "button" stayed held until the next touch (found in the emulator).
  It's now released a few frames after your finger leaves the screen, which
  matters with SLIP on.
- **Emulator:** faster audio-chip emulation, cleaner sound when the
  emulator can't keep up (short clean bursts instead of the machine-gun
  stutter), and sound on Windows.

## What changed in 0.9.6
- **Windows gets everything the Mac had.** The 0.9.5 Windows app was built
  from a stale snapshot of the source: the permanent-file builder with its
  extras, the phase meter module, the PERFORM-pad font fix and several
  deck-side fixes never reached it. The Windows reports of "UPD creation
  stops after 2 minutes", "centre colour module not built" and "PERFORM
  pads install failed (AssertionError 2802)" all trace back to that —
  0.9.6 ships one source for both platforms.
- **Key shift freeze fixed** (tester: MT off → key shift → MT on froze the
  deck): the KEY SHIFT tab is inert while MASTER TEMPO is off, and any
  MASTER TEMPO change resets the key to 0.
- **8 hot cues: tap works too.** Paging was swipe-only; three testers
  naturally tapped the HOT CUE tab. Tapping the HOT CUE tab pages A–C / D–F /
  G–H. (Deck check 2026-11-06: swiping across the pads does not page there
  yet, so tap is the route; making swipe work is a 1.1 candidate.)
- **Phase meter: reads the time digits' own position source.** The word it
  used first freezes on a real deck (the beats never scrolled); it now
  reads the live one, verified in the emulator against a tick-by-tick model.
- **FLAC & Opus can be left out of an install** — it was 10 of the 15–20
  minutes. Untick it on the Mods page and add it later.
- **Permanent (UPD) file presets** — "Phase meter only" and "Waveform
  colours only" one-click presets next to the tick boxes.
- (0.9.6 note, MY SETTINGS rows since replaced by UTILITY) If colours or the phase meter look gone after a trip through MY SETTINGS:
  check [WAVEFORM] is not BLUE and [MODS] is ON in that menu — those rows
  switch them off.

## Tested on a real deck
- **RGB and 3-band waveforms** — the overview strip and the big centre
  waveform, from the colour data rekordbox already exports.
- **Live key shift** — PERFORM › KEY SHIFT moves the key up or down while
  the track plays (MASTER TEMPO on); tempo stays put and the panel shows
  the track's real key.
- **Live themes** — pick colour themes on the deck (UTILITY › THEME); OFF
  brings back the exact stock look.
- **Live stems** — mute vocals / drums / bass / other from PERFORM ›
  STEMS. A mute is heard after about 30 seconds.
- **Beat jump pads** — PERFORM › BEAT JUMP: tap to jump, swipe the row for
  1 up to 64 beats.
- **The permanent (UPD) file** — one tester flashed it on a real player:
  version 1.16 ran with the RGB overview, beat jump, key shift, stems and
  hot cue paging after power-off.

## Working in the emulator, not yet tested on a deck
None of this has been seen on a real deck. The faster stem mute and the
live-position phase meter are the two we are aiming to finish properly in
1.1; the others are in 1.0 as beta features waiting for a deck report:
- **Faster stem mute (beta)** — rewrites the audio the deck has already
  buffered, so a mute is heard in under a second in the emulator.
- **Phase meter with the live position source** — this deck's beats and
  downbeats above the waveform, main screen and PERFORM (the 0.9.5 build's beats stood still on a
  deck; this one reads the clock's own word).
- **Vinyl brake length** — UTILITY › VINYL BRAKE LENGTH, 0.5× to 15×.
  Deck-confirmed 2026-11-06: the stop really does change to the length you
  pick.
- **8 hot cues** — A–H, in pages of three (tap the HOT CUE tab; swiping the
  pads does not page — deck check 2026-11-06).
- **FLAC and Opus** playback.

## Known issues
- **Live key shift (beta, on by default):** v3 fixes the buzz found in
  the code, but it hasn't been heard on a deck yet, and one tester's
  "freeze + file corrupted" report is still being looked into. Untick it
  on the Mods page if you play live.
- **Not yet confirmed on a real deck:** the FLAC fix, the phase meter's
  stock-meter fix with a linked master, key shift v3.
- The emulator plays at real time with clean audio on Apple Silicon (an M5
  holds the audio chip at ~100-104 MHz, where the governor settled it, with
  zero gaps). Under heavy load expect an occasional brief gap rather than
  any change of pitch or tempo. Windows is still slower than real time.
- Stems need PWV6/PWV7 waveform data in the track's .EXT (rekordbox's
  Track Builder can add it); without it the STEMS tab shows the mix only.

## Safety
The cable install lives in the deck's memory: a power-cycle returns it to
stock. The stick loader and the **Permanent (UPD)** tab write firmware, and
the app says so — it refuses to build either until you tick the brick
acknowledgement. The loader-only update changes 9 bytes of Pioneer's own
file, and Pioneer's 1.15 update puts a deck back the same way you flashed it —
keep that file to hand; the same stick will do. The loader only runs when a
stick goes in: it is not part of the boot, so a deck with no stick in it always
starts up stock.

## Open source
All of it — the Mac app, the emulator, every mod and the tools that build
them — is on GitHub under the MIT licence. Pioneer DJ's firmware is not
included; you add your own copy.

Not affiliated with Pioneer DJ / AlphaTheta.
