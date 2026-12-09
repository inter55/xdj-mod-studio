# Layout themes ("view modes"): CDJ-3000 / 1500X / custom on the XDJ-700

Idea (user, 2026-12-07): next to the colour themes, a VIEW choice -- Classic
(stock 700), CDJ-3000, CDJ-1500X, or Custom (pick the parts you want) -- and
the colour themes still apply on top (e.g. 3000 view + Neon Purple).

## Reference material (outside the repo: Pioneer's copyright, never commit)

`~/Downloads/ref/cdj3000-manual/`
- `CDJ-3000_instructions_EN.pdf` -- official instruction manual (89 pages,
  copy-protected PDF; rendered with macOS PDFKit).
- `pages/pNNN.png` + `pages/text.txt` -- every page rendered + its text.
- `screens/` -- 13 screen pictures cut out of the manual;
  `CDJ-3000_screens_overview.png` = all of them labelled on one sheet.
- `user_refs/` -- the user's own 4 reference pictures (main screen with
  3-band waveforms, beat jump panel, browse with previews, browse list).

The 3000's own firmware is not needed for a layout: its screens are a
Linux/Qt program on another chip; nothing runs on the 700. The v3.22 update
was disk-encrypted (2026-10-18); older updates may not be (not checked).

## Screen size

3000 screenshots are 16:9 (958x536 clean capture; the manual gives only
"9 inch"). 700: 800x480 (5:3). Fitting the width leaves heights ~7 % taller
-- invisible in practice. Layout measured on 3000 shots scaled to 800x480
(user_refs/1.webp crop 34,48..1078,623 and 2.png): top bar y 0-60, phase
rows y 86/107, main waveform centre y 205 (half ~50), info row y 322-382,
bottom row y 388-470, overview x 80-700 baseline y 444 max ~40 px.

3000 waveform look (matches the photos): main waveform = three OVERLAID
layers (lows blue tallest, mids amber, highs white smallest), each band
scaled to its own loud level; played side (left of the playhead) drawn
amber/cream; overview = bottom-anchored stack, lows as the body with thin
mids/highs on top. Mock-up: tools/view_mockup.py -> screenshots/view_mockup/.

## 3000 screens -> 700 equivalents

| 3000 screen (manual page) | 700 today | Notes |
|---|---|---|
| Playback / waveform (p21-23, parts 1-26) | main screen | the big one; see parts below |
| Phase meter mode of the same (p21) | our TYPE 1 meter (pm.c) | already in the 3000 style (orange/blue rows) |
| BEAT LOOP / KEY SHIFT / BEAT JUMP panels (p55, p62, p70) | PERFORM tabs (perform_pads) | 3000 puts them as tabs top-right of the waveform screen, pads under the waveform |
| Browse / track list (p19, p24) | stock browse | 3000 rows: preview waveform, artwork, #, title, artist, BPM, key; left category column |
| Search + keyboard (p36) | stock SEARCH | low priority |
| Track filter (p39) | our track filter screen (tfs.c) | already modelled on the 1000MK2/3000 rules |
| Source (p18) | stock source select | low priority |
| Utility (p73) / Shortcut (p79) | stock UTILITY + our rows | a SHORTCUT-style page could replace MY SETTINGS |
| Jog display (p26) | none (700 has no jog screen) | skip |

## Main (playback) screen parts and what we already know on the 700

| # | 3000 part | 700 source (CLAUDE.md section) | status |
|---|---|---|---|
| 2 | enlarged waveform (blue/RGB/3-band) | centre painter + PWV3/5/7 snapshots (cw.c, 36-40, 80) | have colours; full-width redraw = new |
| 3 | beat countdown to next cue | position POSL 0x0C0E6D18 + cue list (169, 72) | data known |
| 5,6 | title / artist / time / BPM / key / artwork line | key text 0x09D30430, BPM 0x09D24692 (188); title text location TBD | partly |
| 7-9 | BEAT LOOP / KEY SHIFT / BEAT JUMP tabs | PERFORM tabs + touch zone table (47-48) | have |
| 10 | phase meter / waveform toggle | pm.c | have |
| 11 | zoom/grid indicator | stock zoom state TBD | find |
| 12,13 | BEAT JUMP / QUANTIZE beat value boxes | QUANTIZE 0x0C0E6B5C (204); BJ size rows 0x080B7D18 (30) | have |
| 14,15 | player no. / track no. | stock | find |
| 16,17 | A.HOT CUE / AUTO CUE | stock settings | find |
| 18 | time (REMAIN, ms) | position 1/150 s + length 0x0BA3C050 (196) | have |
| 19 | SINGLE/CONTINUE | UTILITY setting | find |
| 20,21 | tempo % and range | tempo chain (52-59); range word TBD | partly |
| 22,23 | BPM + MASTER/SYNC | link mirrors (189); sync flag TBD | partly |
| 24 | MT indicator | MT state 0x0B6C4308 (52) | have |
| 25 | key (green when related) | key text + track-filter related-key rule (188) | have |
| 26 | overall waveform + cue markers | overview painter + our cave (33, 188 markers) | have |

## CDJ-1500X reference

`~/Downloads/ref/cdj1500x-manual/`: official instruction manual (130 pages,
from a retailer mirror; 32 screen pictures in `screens/`, low resolution),
the rekordbox hardware diagram, and `web_refs/` = AlphaTheta's own product
page images (2560x1600 / 1200x750, sharp; `cdj1500x_features_hotspot_3`
= plain playback screen, `_modal_*` = LOOP / MEMORY CUE / BEAT JUMP / SLIP
panels, `_display_light` = its LIGHT appearance). The 1500X screen is 16:10.

1500X playback screen (800x480 coords): status bar y 0-50 (device box,
artwork, title + "time | BPM | key", tab buttons, clock, menu), BACK button
+ the OTHER deck's waveform strip y 58-100 with both decks' bar countdowns,
main waveform centre y 212 (playhead CENTER), info row y 349-394 (PLAYER,
TRACK, GATE CUE, SMART/AUTO CUE, time, TEMPO box with range + MT, BPM box
with SYNC + MASTER), bottom row y 400-480 (Q, BEAT LOOP, SLIP, overview
with cue flags, PHRASE strip from rekordbox PSSI, BPM ruler, VINYL SPEED,
VINYL). Waveform style: bands stacked outward from the centre (white highs
core, orange mids, thin blue lows edge), transients peaky.

PSSI (phrases) in the .EXT is XOR-masked in current exports: mask
CB E1 EE FA E5 EE AD EE E9 D2 E9 EB E1 E9 F3 E8 E9 F4 E1 (+ entry count),
from body offset 18 (view_mockup.phrases; verified mood 1, 20 phrases).

## Fonts (matched against the real screens, 2026-12-07)

Both decks: track title + info line = Lucida Grande-like humanist sans
(double-storey g, open C, straight M); big numbers (time, BPM, player,
track, tempo) = Helvetica Neue Light-like (tall, square colon dots); labels
and buttons = Helvetica Neue Medium/Bold-like. The mock-up uses the Mac
fonts. ON THE DECK we cannot ship Apple's fonts: the renderer needs freely
licensed lookalikes (e.g. an OFL humanist sans for titles, an OFL grotesk
light for numbers) rendered to our own glyph tables, or glyphs taken from
the user's own firmware files (the 1000MK2 font precedent).

## Every mod screen gets each view's style (user requirement 2026-12-07)

A view mode is not only the main screen: everything we draw must follow the
chosen view (Classic / 3000 / 1500X / Custom) and the colour theme on top.

| Our screen (code) | 3000 reference | 1500X reference |
|---|---|---|
| Main playback screen (new renderer) | manual p21-23, user_refs 1/2 | web_refs hotspot_3, manual p24 |
| PERFORM tabs + pad rows: HOT CUE pages A-C/D-F/G-H, BEAT JUMP, KEY SHIFT, STEMS (perform_pads, hotcue8, hcpad) | BEAT LOOP / KEY SHIFT / BEAT JUMP panels p55/p62/p70, user_refs/2 | modal_loop / modal_beat-jump / modal_memory-cue, manual p86-98 |
| TOUCH FX panel (touchfx/tfx.c) | no Pioneer equivalent: build from that view's pads/buttons | same, from 1500X buttons |
| TRACK FILTER screen + funnel button (trackfilter/tfs.c) | manual p39 | manual p60 |
| Phase meter Type 1 (phasemeter/pm.c) | phase rows on the playback screen (p21) | other-deck strip + bar countdowns |
| UTILITY rows (utility/ut.c) | manual p73 UTILITY, p79 SHORTCUT | manual p106 UTILITY, p117 SHORTCUT |
| MY SETTINGS rows (mysettings) | SHORTCUT p79-80 | SHORTCUT p117-119 |
| Hot cue markers A-H on the overview (hc.c markers) | overview flags (p21) | overview flags (hotspot_3) |
| Key shift panel text, stems pads | KEY SHIFT p70 | (none: build in 1500X button style) |
| Light mode (lighttext, themes) | none | 1500X APPEARANCE: LIGHT (web_refs display_light) |

Consequence for the build: our C/asm drawers (pads, tfx, tfs, pm, hc, ut)
must take their geometry, fonts and colours from ONE shared style table
(per view) instead of constants, so a view switch restyles every screen.
1500X manual screens: `~/Downloads/ref/cdj1500x-manual/CDJ-1500X_screens_overview.png`.

## Mock-ups so far (all Mac-only pictures)

tools/view_mockup.py (main screen, --view 3000|1500x) and
tools/view_mockup_screens.py (TRACK FILTER both pages + TOUCH FX, both
views) -> screenshots/view_mockup/ (compare_*.png sheets).

Font (user 2026-12-07): MTT Roma (~/Downloads/mttroma-1) for all text,
every "0" drawn 74 % wide (the real decks' 0 is a tall oval). Symbols Roma
lacks (less-or-equal, arrows) come from Arial Unicode. MTT Roma is
commercial (Mattia Bonanomi / MyFonts, no licence file in the download):
fine for mock-ups, the deck build needs an embedding licence or a
free lookalike.

## Decisions

- 2026-12-07 (user): the 700's own touch buttons BROWSE / TAG LIST / INFO /
  MENU / PERFORM take the 3000's top-right tab spot (5 tabs, 66 px wide);
  BEAT LOOP / KEY SHIFT / BEAT JUMP live inside PERFORM. Long titles are
  cut with "..." before the tabs.

## How it would be built (same techniques as Touch FX / phase meter)

1. One renderer module (C, sh-elf-gcc) chained on the flush hook: while a
   view mode is active on the main screen, strip the stock 2DG commands for
   the replaced areas (pm.c / tfx.c strip technique) and draw our own.
2. All colours from the active theme row (theme blob, ts.c) -> view + colour
   themes combine.
3. Repaint only changed parts (dirty rectangles); full repaint only on
   screen change. Speed check needs the deck (emulator can't show frame rate).
4. Layout described as data (element, x, y, w, h, style) so "Custom" is a
   picker in Mod Studio writing that table.
5. Size: renderer code + fonts fit the RAM caves; any big artwork rides the
   USB-stick mods file, not the flash update (~15 KB left there).

## Order

1. Mock-up (Mac only): 3000-style main screen at 800x480 with a colour
   theme, from the manual pictures. Decide if it is worth it.
2. Emulator prototype: main screen takeover, live time/BPM/waveform.
3. Deck check (speed, touch zones), then PERFORM and browse.
4. Custom picker in Mod Studio. 1500X layout once its screens are collected
   (model internals unknown; check its update file).

## Deck test (emulator gate, 2026-12-07)

`tools/view_deck_test.py` draws the 3000 and 1500X main screens from a real
track's own ANLZ data, writes them through a loaded deck snapshot's
framebuffer in the deck's format, and reads them back the way the scan-out
does. It is the gate a firmware renderer must pass before a real-deck
session, and it fixes the frame geometry that renderer has to fit.

    .venv/bin/python tools/view_deck_test.py            # both views, stock
    .venv/bin/python tools/view_deck_test.py --view 1500x --theme neon-purple

Checks per view (24/24 PASS on 2026-12-07): exactly 800x480 and 768,000
bytes per buffer; written to both buffers and read back from the displayed
one; RGB565 round-trip within the panel's 7/255-per-channel limit (measured
max 7, mean 0.68); more than a quarter of the screen differs from the stock
UI; every documented layout band has ink (top bar/tabs, phase rows, main
waveform, info row, bottom row); and the snapshot really has a track up
(mode 3/5, title buffer non-empty). The deck's real screen is on the left of
`screenshots/view_deck/<view>_<theme>_compare.png`, the view on the right.

## Deck module (static view, 2026-12-07)

`tools/viewshot_apply.py` installs a RAM-only module that puts the view on
the real main screen; `tools/viewshot_test.py` is its emulator gate. PASS
on both views: the frame is byte-exact in the layer and in both scan-out
buffers, PERFORM and BROWSE stay stock, `vs_mode=0` stops drawing, and
unhooking restores the stock flush.

    .venv/bin/python tools/viewshot_apply.py --survey      # read-only first
    .venv/bin/python tools/viewshot_apply.py --view 1500x  # repeat to arm
    .venv/bin/python tools/viewshot_apply.py --revert
    .venv/bin/python tools/viewshot_apply.py --status

**How it works.** The module chains onto the display-flush hook
(`0x08C92E20`, stock `0x08E7D278`) as a tail-jump chain. The stock paints
its dynamic waveform as many thin strips between flips, so every gated job
first restores the two scan-out buffers (`0x0E780000`, `0x0E83B800`, stride
800) from the frame; the full-screen job (`w[29] == 0x032001E0`) also
restores the source layer (`w[14]`) so the flip composites the clean
picture. Gate: `*0x0BA371D4 == 1` (main screen) and track mode 3 or 5.
Cave `0x09960000..0x0996D000` (the 52 KB hole between the track filter and
FLAC/Opus; 1500X 52,560 B, 3000 49,228 B), an all-states-zero band in the
recorded deck survey.

RLE: one byte for background runs (1..127, `0x00`+u16 longer), two for
colour runs (`0x81..0xff` = 1..127 plus a palette byte, `0x80`+u16+byte
longer). Palette index 255 is the background by construction, which is
what keeps a full frame under 52 KB.

**Honest limits.** The picture is a frame, not a renderer: its title, time
and BPM are the mock-up's data, not the loaded track's, and it does not
change with playback. PERFORM, BROWSE, UTILITY and the home screen stay
stock. Still needs a deck:

- install and verify through the USB shell (survey, write sessions, arm),
- full repaint cost while playing (two 800x480 blits per gated job; the
  emulator says the hook survives, the deck's frame budget is unmeasured),
- panel gamma/brightness against the mock-up,
- touch: tabs and pads must hit the stock zones (nothing is drawn over
  them, so they should).

## 2026-12-08: fonts, deck screen check, first deck test

- Font: League Spartan (SIL OFL, tools/fonts/LeagueSpartan-VF.ttf), the
  free lookalike of MTT Roma (which is commercial and must not ship).
  Weights 300/400/500; the 0 narrowed to 0.93 (it is 7 % wider than the 8).
  Text is drawn at 4x and shrunk: pixel-snapped outlines gave uneven
  letter gaps at small sizes.
- Title-bar artwork = the track's own cover (embedded picture via ffmpeg).
- Deck screen check: `XDJ_MOCK_DECK=1 XDJ_MOCK_OUT=... ` renders every
  mock-up as the deck can show it (no text under 9 px, text smoothing cut
  to 4 levels like the deck's font blend, 16-bit RGB565 colour).
  screenshots/view_mockup/compare_deckscreen.png. 1-bit text looked broken;
  4-level smoothing reads fine. Some phrase labels get shortened at 9 px.
- Mock-ups now cover: main, PERFORM (4 modes), TOUCH FX, TRACK FILTER (both
  pages), UTILITY (new MODS category with a VIEW row), SHORTCUT (replaces
  the MY SETTINGS popup), light mode (tools/view_mockup_light.py,
  post-process; waveforms stay on black like the 1500X).
- First deck test (VIEW TEST 1): tools/viewtest/ (vt.c, League Spartan
  Light time digits, 2-bit alpha glyphs from mkglyphs.py) redraws the
  stock REMAIN time on the main screen every flush; flush-hook chain,
  base 0x097C0000 (RAM installs only: the permanent UPD's key-shift DSP
  copy uses 0x097A0000..0x09800000). Emulator PASS (tools/viewtest_test.py),
  pretend deck PASS (survey/install/reinstall/revert/install).
  Steps: docs/DECK_SESSION_VIEWTEST.md.

## 2026-12-08: how the 700 builds its screen, and the view engine design

Measured in the emulator (display lists logged per frame on the main
screen, real audio chip, a track playing):

- The screen is put together by 8 "present" lists per frame, one textured
  quad each, into the framebuffer: the UI layer 0x09D52B00 (800x480), the
  centre waveform layer (504x143 at 116,170), the overview layer (504x34
  at 116,407), two position-bar layers (512x5 at 116,443), the playhead
  marker (8x43), the minute ticks (500x6 at 116,450) and the cue-marker
  layer (528x60 at 108,399). Moving or stretching any of them = rewriting
  that quad's 4 corner words.
- The UI layer is rebuilt every frame: 4 clear fills (whole screen, inner,
  bottom panel, waveform area) + about 68 artwork sprites, one list each
  (tabs, buttons, digit sprites for time/BPM/tempo, phase-meter rows...).
  The title and key text are CPU-drawn into it (the text blender), also
  every frame.

View engine (deck module, to build next; proven as a prototype in
tools/view_proto.py, screenshots/view_proto/).

REVISED after the first prototype (user: "waveforms look worse, text falling
off"): stretching the stock waveform layers (504 -> 800 columns, stock blue
style) and lifting the stock title pixels both look clearly worse than the
mock-ups. The prototype now hides EVERY stock sprite and live layer and our
renderer draws the whole view from live values -- the result matches the
mock-ups. So the deck engine must paint its own waveforms (from the same
3-band data cw.c already snapshots: PWV7 detail, PWV6 overview) and its own
title (the deck keeps the loaded track's title / album / artist as UTF-16 at
0x09D283E0 / 0x09D284E0 / 0x09D285E0, 0x100 B each). Cost on the deck: the
centre waveform scrolls, so per frame = one 2D-engine copy (shift by the
columns played) + drawing only the new columns; overview = one played-part
recolour column per few seconds; fields = only when their value changes.

Earlier plan (kept for reference):

1. Display-list rewrite on the flush hook (the same hook every module
   chains): present quads of the live layers get the view's boxes; UI-layer
   clears and stock sprites become NOPs (or are moved, by sprite address).
2. Chrome: the view's static picture (from the mock-up renderer, deck-screen
   version) written into the UI layer ONCE (nothing clears it any more);
   redrawn on screen/theme change. Stored compressed (palette + run length;
   ~tens of KB per view), theme = palette remap.
3. Live fields each frame from RAM: remaining time (0x0BA3C050 length in
   1/150 s, 0x0C0E6D20 position ms), BPM x100 (0x09D24692), tempo s16 in
   0.01 % (0x0B6C3ED0), key, track no.; League Spartan glyph tables with
   2-bit alpha (as tools/viewtest), only the changed boxes redrawn.
4. Title text: the text blender's writes in the stock title rectangle are
   redirected (offset) into the view's title spot; the stock title is
   redrawn every frame, so a copy-after approach collides with anything the
   view places at y 79..102 (where the 3000 has its phase rows).
5. Phase rows from our own phase meter module (it gains a position per
   view) instead of the stock rows.
6. Waveform colours: our centre painter (cw.c) already paints per-row
   colours; 3000 = overlaid bands (its 3-band mode), 1500X = bands stacked
   outward from the centre (new mode).
7. Touch: the stock hit-test zones (table 0x080D5D38) are moved to the
   view's button positions (RAM data, per view).
8. Other screens (BROWSE, PERFORM, UTILITY...) stay stock at first; each
   gets its own layout table later (they are built the same way).

Open questions for the engine: the order of the text blender vs the sprite
lists (decides when chrome repairs happen); whether the stretched waveform
(504 -> 800 columns, nearest pixel) looks even on the real 2D engine; CPU
cost of the field redraws at 30 fps (the view test answers this).

## 2026-12-08: Studio redesign + Community (hidden)

- Nav is now Home / Look / Tracks / Install / Try it, Settings behind the
  gear. Home = hero + three steps (look, tracks, install) + the cable card.
- Look (was Theme Builder): Screen (Classic / CDJ-3000 / CDJ-1500X cards),
  Colour (swatches + own colour; sliders/save folded under "Fine-tune"),
  Waveform. 3000/1500X previews come from /api/viewpreview (our renderer,
  the picked track or a demo track). Choice saved as settings "look".
  3000/1500X are marked "Coming to the deck" -- preview only for now.
- 1500X clock: the real time, one line ("8:20 AM"), view_mockup.clock().
  On the deck the time needs the deck's own clock (unverified, see notes).
- Community (studio/community.py), NOT RELEASED: shown only with
  XDJ_COMMUNITY=1 or settings "community": true. Shares are ~300-byte JSON
  (.xdjshare: theme numbers or a screen style + theme), strictly validated
  (unknown keys / out-of-range = refused); no pictures, no code, nothing
  from the user's library -- previews are drawn locally on a demo track.
  Catalogue = index.json (https or folder) with SHA-256 per file; path
  tricks and mismatches are skipped. "Share this look" saves the file to
  Downloads; "Submit it" opens the submission page. The catalogue repo
  (xdj-mods/community) does NOT exist yet -- creating it is the user's call.

## 2026-12-08 Design your own screen (dev only, not released)
- tools/screen_spec.py: a screen = JSON spec (font id, 9 colours, radius,
  caps, blocks top-to-bottom: header/beatbar/waveform/tiles/overview/
  buttons with heights + a few options; waveform takes the space left).
  clean() refuses anything else. 8 free fonts in tools/fonts (OFL, licence
  file next to each). Presets: studio, big-wave, minimal.
- Studio Look page: 4th card "Your own" -> designer (preset, font, corners,
  capitals, colours, parts on/off + order + height). Saved in settings
  look.screen; GET /api/screenspec, /api/screenpreview?spec=.
- Community: kind "screen" shares the spec (still behind XDJ_COMMUNITY).
- Deck: nothing yet. The deck view engine must draw the same fixed blocks
  from the same spec fields (fonts as pre-rendered glyph tables).
- (same day) FROM SCRATCH: a spec may hold "items" instead of "blocks":
  up to 40 pieces placed anywhere (x/y/w/h, drawn in order): box, line,
  your text (24 letters), title, artist, cover, player number, menu
  buttons, bar+beat, waveform (one), overview (one), time, tempo, key,
  BPM, touch button (10 kinds). Colours by role, never free hex per piece.
  to_items() turns any stacked design into pieces; BLANK = just a waveform.
  App: designer mode "Place anywhere", "Blank screen (from scratch)",
  Add/Copy/Delete/front/back, drag + corner-resize on the preview (4 px
  snap, Alt = free). /api/screenfree converts. Deck engine must draw the
  same piece list (each piece = a fixed drawer in a rectangle).
