# 1.4 plan (started 2026-12-01)

## 1. Live key shift + Touch FX together (both on by default, phase meter on)

Done: one audio-chip engine does both (tools/fx_dsp/fx.c, FX_KEY=1, 2,480 B,
emulator PASS on its own and combined; CLAUDE.md sec. 195).

Status 2026-12-06 (emulator only, nothing built into the apps, not on a deck):
1. DONE tfx.c (FX_KEY build, default): the panel is the only writer of
   0x09D24DD8 every flush: effect bits from the pad + key from PST+60 RTKEY
   + 5-bit depth; no effect + key 0 = WORD_OFF; key only = 0x80000000|key;
   MODS OFF = WORD_OFF.
2. DONE perform_pads.py: FEATB bit 8 (FB_FXWORD) re-points the three
   RT_KEYWORD literals (KSSTEP + two in RTKEEP) at KWSHADOW = KQTAB-4, so
   the KEY SHIFT tab only steps RTKEY; perform_pads_apply --fx-word.
3. DONE build_fxh.sh builds FX_KEY=1 FX_PITCH=1 FX_NO_RING=1 by default
   (fx.bin 2,480 B, same bytes as the engine proven with key + gate).
4. DONE deck_session: --keyshift with --touchfx = combined (5k skipped,
   "carried by the TOUCH FX engine"); Studio: Both is the default; the
   emulator's "Both" now reaches the image build (it was dropped before);
   UPD page: Touch FX includes key shift.
5. Tests: touchfx.py emu PASS (new combined-key leg 11b); touchfx_e2e PASS
   on the hot-installed combined engine (cache/emu_fxkey_playing.pkl);
   mock install --mode 3band --keyshift --touchfx --phasemeter rc 0, every
   step PASS, verify_install PASS (FEATB 0x8, engine in DDR, NOP live);
   stick pack recorded (1105 runs, 343 KB) -> loader replay 1107/1107 applied, 330,199 bytes checked, 0 wrong, engine call word live: PASS.
   touchfx_stress: play rate holds on the plain snapshot; one effect-switch
   tap does not land in some runs (test timing; seen with any engine word).
6. OPEN deck: listen (key + each effect, key while an effect is held, MT off
   message). Only then into a release.

## 2. USB-stick mods file on a LINKed deck that has no stick

Blocker: the obvious trigger (the LINK file-open pool 0x08DDF7F4) is
already hooked by the LINK colour mod inside the pack, so the pack's
"old bytes" check would refuse the whole file. Needs a different trigger
that runs before any track load on a deck with no stick (LINK mount path
research), then a new stick reader (ld.bin), loader update on BOTH decks,
and a two-deck LINK test.
