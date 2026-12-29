#!/usr/bin/env python3
"""deck_session.py [--mode rgb|3band|blue] [--skip-survey]

ONE command to put the proven mods back on a freshly booted deck (all
RAM-only; a power-cycle always returns the deck to stock):

  1. read-only survey of the snapshot area (SNAP .. +0x44000)
  2. RGB overview + snapshot code   (tools/rgb_overview_apply.py MODE,
                                     re-run until PASS: chunked, armed
                                     in its own fresh session)
  4. waits for the USB stick to be EJECTED (no track loaded), then
  5. RGB centre waveform            (tools/rgb_detail_apply.py, re-run
                                     until PASS; refuses if a track is
                                     loaded)
  5c colour waveforms over LINK  (tools/linkrgb_apply.py: fetches a LINK
                                     track's colours from the other deck's
                                     stick; skipped with --no-linkrgb / blue)
  5b stems version switching (tools/vredirect_apply.py, same gate)
  (5c MY SETTINGS rows: retired in 1.0, UTILITY has them all)
  .. (old)                          (tools/mysettings_apply.py, same gate:
                                     BROWSE > MENU: [MODS] [WAVEFORM]
                                     [BEAT JUMP] [KEY/STEMS])
  5u UTILITY rows                  (tools/utility_apply.py: the same mod
                                     rows at the end of hold-MENU UTILITY,
                                     which scrolls -- all rows on linked decks)
  5f 8 hot cue pages               (tools/hotcue8_apply.py, after the pads)
  5e theme switching               (tools/theme_switch_apply.py: survey,
                                   tables, then the entry word)
  5k real-time key shift           (tools/keyshift_hot_apply.py: read-only
                                     probe, then a live patch of the audio
                                     chip -- no restart, stick out; PERFORM
                                     > KEY SHIFT < > then shifts live, MASTER
                                     TEMPO ON)
  5x TOUCH FX                       (tools/keyshift_hot_apply.py --engine fx:
                                     the same live audio-chip patch as 5k,
                                     carrying the FX engine, which since 1.4
                                     also does key shift -- with --keyshift
                                     too, 5k is skipped and this engine does
                                     both; then tools/touchfx_apply.py: the
                                     PERFORM > TOUCH FX screen; MASTER TEMPO ON)
  5t TRACK FILTER                  (tools/trackfilter_apply.py, opt-in
                                     --trackfilter: survey, then install;
                                     UTILITY > TRACK FILTER / FILTER BPM /
                                     BPM RANGE / KEY / COLOR / RATING)
  5p INSTANT DOUBLES               (tools/doubles_apply.py; --no-doubles)
  5q BPM + KEY IN THE LISTS        (tools/listinfo_apply.py; --no-listinfo)
  5y TITLE-BAR KEY                 (tools/titlekey_apply.py, with key shift:
                                     shifted key + offset in the title bar;
                                     MASTER TEMPO twice = KEY SHIFT tab)
  5j BEAT-JUMP RETRY               (tools/bjqueue_apply.py: quick BEAT JUMP
                                     taps the deck drops are queued and
                                     pressed again; 64 with no room = 2 x 32)
  5w NEW LOOK                      (tools/viewengine_apply.py, opt-in --look:
                                     player + PERFORM screens)
  5d PERFORM pads                  (tools/perform_pads_apply.py: BEAT JUMP
                                     row + hot-cue swipe, the touchscreen
                                     pads; hooks armed with
                                     atomic LW after a self-test; needs the
                                     PERFORM screen CLOSED)

Each step is a separate tool process; the shell library enforces one
session at a time + a 30 s gap after each (long sessions wedge the
deck's USB). Stops at the first FAIL/timeout and says what to do.
"""
import argparse
import os
import subprocess
import sys
import time

PY = sys.executable
sys.path[:0] = [".", "tools"]
# one process, shared deck connection (see xdj700_usb_shell.SHARE_MAX_S);
# XDJ_SHARE_SESSION=0 = the old one-process-per-step behaviour
os.environ.setdefault("XDJ_SHARE_SESSION", "1")


def _script(path):
    """the packaged apps ship compiled tools only (tools/x.pyc, no .py)"""
    if path.endswith(".py") and not os.path.exists(path) and os.path.exists(path + "c"):
        return path + "c"
    return path


def _cmd(args):
    """command line that runs a tool script (packaged app: its own runtime)"""
    a = [_script(args[0])] + list(args[1:])
    return [PY, "--run-tool"] + a if getattr(sys, "frozen", False) else [PY] + a


def _inproc(args):
    """Run an installer script inside THIS process (shared deck session:
    xdj700_usb_shell XDJ_SHARE_SESSION). Returns (output, new opens)."""
    import contextlib
    import io
    import runpy
    import traceback
    import xdj700_usb_shell as S
    import fastload
    fastload.LAST_WROTE = False
    if os.environ.get("XDJ_HANG_DUMP"):              # debugging aid
        import faulthandler
        faulthandler.dump_traceback_later(int(os.environ["XDJ_HANG_DUMP"]),
                                          repeat=True, file=sys.__stderr__)
    o0 = S.OPENS
    buf = io.StringIO()
    argv = sys.argv
    args = [_script(args[0])] + list(args[1:])
    sys.argv = [args[0]] + list(args[1:])
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            try:
                runpy.run_path(args[0], run_name="__main__")
            except SystemExit as e:
                if e.code not in (None, 0):
                    print(e.code if isinstance(e.code, str) else f"exit {e.code}")
            except BaseException:
                traceback.print_exc()
    finally:
        sys.argv = argv
    return buf.getvalue(), S.OPENS - o0


def run(args, show=("RESULT", "FAIL", "REFUSED", "pacing", "Timeout",
                    "ZERO", "nonzero", "complete", "left", "track length",
                    "32-bit", "reusing", "fastload:", "short", "Error",
                    "rror:", "aborting")):
    if os.environ.get("XDJ_SHARE_SESSION") == "1":
        out, opens = _inproc(args)
    else:
        p = subprocess.run(_cmd(args), capture_output=True, text=True)
        out, opens = p.stdout + p.stderr, 1
    # one line per real deck connection: the Studio counts these for its
    # progress bar / time estimate (connections are the real cost: ~30 s pace)
    for _ in range(opens):
        print("  @session", flush=True)
    for line in out.splitlines():
        if any(s in line for s in show):
            print("   ", line.strip(), flush=True)
    return out


POWER = ' Switch the XDJ-700 OFF and ON, wait for its home screen, then install again (once).'


def bad(out):
    return any(s in out for s in ("FAIL", "Timeout", "Traceback",
                                  "found 0 shell"))


def until_pass(args, label, max_runs=40):
    for i in range(1, max_runs + 1):
        print(f"  {label}: session {i}", flush=True)
        out = run(args)
        if "RESULT: PASS" in out:
            return True
        if "REFUSED" in out:
            return "refused"
        if bad(out):
            return False
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="rgb", choices=["rgb", "3band", "blue"])
    ap.add_argument("--skip-survey", action="store_true")
    ap.add_argument("--no-versions", action="store_true",
                    help="(kept for compatibility, ignored)")
    ap.add_argument("--no-pads", action="store_true",
                    help="skip 5d (PERFORM pads)")
    ap.add_argument("--no-hotcues", action="store_true",
                    help="skip 5f (8 hot cue pages)")
    ap.add_argument("--no-stems", action="store_true",
                    help="skip 5g (live stems)")
    ap.add_argument("--no-opus", action="store_true",
                    help="FLAC only in 5h (no Ogg Opus decoder): much shorter")
    ap.add_argument("--no-flac", action="store_true",
                    help="skip 5h (FLAC playback)")
    ap.add_argument("--no-linkrgb", action="store_true",
                    help="skip 5c: colour waveforms on a deck that loads over LINK")
    ap.add_argument("--no-themes", action="store_true",
                    help="skip 5e (on-deck theme switching)")
    ap.add_argument("--brake", type=float, default=0,
                    help="also 5v: VINYL BRAKE length x this (0.5..20; "
                         "stock = 1; opt-in until proven on hardware)")
    ap.add_argument("--mkfont", action="store_true",
                    help="also 5n: the XDJ-1000MK2 system font (needs your own "
                         "1000MK2 firmware image, MK2_IMG; opt-in until proven "
                         "on hardware)")
    ap.add_argument("--no-doubles", action="store_true",
                    help="skip 5p: hold SYNC = load the linked deck's track, on the same beat")
    ap.add_argument("--assist", type=int, default=0,
                    help="also 5s: set helpers, 1 = warning before a track ends, 2 = safety loop on its last bar, 4 = set time, 8 = countdown to the mix-out point, 16 = phrase colours (add them up)")
    ap.add_argument("--pairs", default="", metavar="FILE",
                    help="with --trackfilter: tracks mixed together before (tools/pairs.py), first in SMART")
    ap.add_argument("--energy", default="", metavar="FILE",
                    help="with --trackfilter: how much each track drives (tools/energy.py), SMART's ENERGY button")
    ap.add_argument("--setrec", action="store_true",
                    help="also 5o set recorder: writes what the decks do to XDJMODS/SET.LOG (tools/setlog.py makes a DAW project of it)")
    ap.add_argument("--no-fxrow", action="store_true",
                    help="TOUCH FX without SAVE, the four presets and ECHO OUT")
    ap.add_argument("--no-listinfo", action="store_true",
                    help="skip 5q: BPM + key next to every track in the lists")
    ap.add_argument("--no-titlekey", action="store_true",
                    help="skip 5y: shifted key in the title bar + double-tap "
                         "MASTER TEMPO -> KEY SHIFT tab (on with key shift)")
    ap.add_argument("--no-bjqueue", action="store_true",
                    help="skip 5j: beat-jump retry (quick BEAT JUMP taps all land)")
    ap.add_argument("--fps30", action="store_true",
                    help="also 5r: 30 fps screen (stock 20; opt-in until "
                         "proven on hardware)")
    ap.add_argument("--phasemeter", action="store_true",
                    help="also 5m: Type 1 phase meter (needs the PERFORM pads; "
                         "opt-in until proven on hardware)")
    ap.add_argument("--trackfilter", action="store_true",
                    help="also 5t: TRACK FILTER in BROWSE (BPM +- range, key, "
                         "colour, rating; set in UTILITY; opt-in until proven "
                         "on hardware)")
    ap.add_argument("--keyshift", action="store_true",
                    help="also 5k: real-time key shift (live patch of the audio "
                         "chip, no restart; opt-in until proven on hardware)")
    ap.add_argument("--touchfx", action="store_true",
                    help="also 5x: TOUCH FX (live patch of the audio chip like "
                         "--keyshift, carrying the FX engine instead; needs the "
                         "pads; opt-in until proven on hardware)")
    ap.add_argument("--look", default="",
                    help="also 5w: a new look for the player + PERFORM screens: "
                         "3000 1500x club retro minimal studio, or a design "
                         ".json (tools/viewengine_apply.py; beta)")
    ap.add_argument("--start", default="",
                    help="also 5z: the UTILITY choices the deck begins with, "
                         "e.g. theme=crimson-red,brake=4x (tools/start_settings.py)")
    ap.add_argument("--bands", default="",
                    help="own 3-band waveform colours, low-mid-high, e.g. "
                         "ff2020-ffa000-40c0ff (the deck's own screen and a "
                         "built-in --look)")
    ap.add_argument("--meter", default="", choices=["", "stock"],
                    help="stock = a --look's beat rulers like the deck's own phase meter")
    a = ap.parse_args()
    import modcheck
    if modcheck.problems():                  # nothing has been sent yet
        sys.exit("STOP: the mod files do not belong together:\n  " + "\n  ".join(modcheck.problems()))
    if a.meter:
        os.environ["XDJ_METER"] = a.meter
    if a.bands:                               # before anything imports rgb_overview
        import re
        if not re.fullmatch(r"[0-9a-f]{6}(-[0-9a-f]{6}){2}", a.bands):
            sys.exit("STOP: --bands wants three colours like ff2020-ffa000-40c0ff - nothing installed.")
        os.environ["XDJ_BANDS"] = a.bands
        if a.look and not a.look.endswith(".json") and a.look != "classic" and "@" not in a.look:
            n, _, d = a.look.partition("+")
            a.look = f"{n}@{a.bands}" + ("+" + d if d else "")
    if a.start:                               # a typo stops here, not after 20 minutes
        import start_settings as SS
        try:
            a.start = SS.text(SS.parse(a.start))
            th = SS.parse(a.start).get("theme")
            if th:                            # every step below must pick the same themes
                os.environ["XDJ_THEME_FIRST"] = th
        except ValueError as e:
            sys.exit(f"STOP: {e} - nothing installed.")
    # 1.4: --keyshift with --touchfx = the combined engine (tools/fx_dsp/fx.c
    # FX_KEY): one audio-chip patch carries both, TOUCH FX writes the word
    # and the KEY SHIFT tab only steps the key (pads --fx-word).
    both = a.touchfx and a.keyshift
    if a.touchfx and a.no_pads:
        sys.exit("--touchfx needs the PERFORM pads (drop --no-pads)")
    # public checkouts have no build/ output (gitignored): stage the
    # committed prebuilt deck modules so the *apply tools find them
    try:
        import shbuild
        shbuild.stage_prebuilt()
    except Exception:
        pass
    # 2026-10-12 lesson (session 5 freeze): every mod together must PLAY in
    # the emulator before anything goes on a deck. ~3 min.
    ckpt = os.environ.get("CKPT", "cache/emu_track_loaded.pkl")
    if not os.environ.get("XDJ_SKIP_PLAYTEST") and not os.path.exists(ckpt):
        # the play test needs a track-loaded emulator snapshot made from the
        # developer's own library; public installs don't have one (it ran,
        # crashed on the missing file and reported a "freeze").
        print("0/5 emulator play test skipped (no track-loaded snapshot on this Mac)",
              flush=True)
    elif not os.environ.get("XDJ_SKIP_PLAYTEST"):
        print("0/5 emulator play test with every mod installed (about 3 min)", flush=True)
        r = subprocess.run(_cmd(["tools/repro_freeze.py"]), capture_output=True, text=True)
        if "RESULT: PASS" not in r.stdout and "RESULT:" not in r.stdout:
            sys.exit("STOP: the emulator play test could not run - nothing installed.\n"
                     + (r.stdout + r.stderr)[-600:])
        if "RESULT: PASS" not in r.stdout:
            sys.exit("STOP: the mods freeze in the emulator - nothing installed.\n"
                     + r.stdout[-600:])
        print("    RESULT: PASS - the mods play together in the emulator", flush=True)
    sys.path.insert(0, "tools")
    import rgb_overview as RO
    t0 = time.time()

    print("0b  checking the deck: firmware 1.15, no earlier mods in memory", flush=True)
    out = run(["tools/deck_check.py"], show=("RESULT", "STOP", "differs", "re-pointed"))
    if "RESULT: PASS" not in out:
        stop = [l.strip() for l in out.splitlines() if l.strip().startswith("STOP")]
        sys.exit(stop[-1] if stop else "STOP: couldn't read the deck over USB." + POWER)

    # 2026-12-13: without this, showing a big embedded cover (an un-exported
    # file) makes the deck unpack the picture over our modules = freeze
    print("0c  keep album covers out of the mods' memory")
    if until_pass(["tools/artguard.py"], "covers") is not True:
        sys.exit("STOP: the album cover fix could not be installed - nothing else installed." + POWER)

    if not a.skip_survey:
        print("1/5 read-only survey of the snapshot area")
        end = RO.SLOT5 + RO.SLOT5_MAX
        ranges = [f"{a0:x}:{min(0x10000, end - a0):x}"
                  for a0 in range(RO.SNAP, end, 0x10000)]   # 64 KB per range
        import json
        try:
            known = json.load(open(os.path.expanduser(os.environ.get(
                "XDJ_SURVEY_CACHE", "~/.xdj700_surveys.json"))))
        except Exception:
            known = {}
        seen = any(all(f"{int(r.split(':')[0], 16):#x}:{int(r.split(':')[1], 16):#x}" in v
                       for r in ranges) for v in known.values())
        # remembered on this deck: ONE spot-check session; else 64 KB/session
        for grp in ([ranges] if seen else [[r] for r in ranges]):
            out = run(["tools/deck_zero_survey.py"] + grp)
            if out.count("ALL ZERO") < len(grp) and "nonzero" not in out:
                # no answer (not data): the USB link hiccuped -- try once more
                print("    no clean answer from the deck - retrying that check once", flush=True)
                out = run(["tools/deck_zero_survey.py"] + grp)
            if out.count("ALL ZERO") < len(grp):
                tail = [l for l in out.strip().splitlines() if l.strip()][-3:]
                for l in tail:
                    print("    (deck said) " + l.strip()[:160], flush=True)
                sys.exit("STOP: safety check failed (memory not empty, or the USB "
                         "link dropped) - nothing installed." + POWER)
    print(f"2/5 waveform overview ({a.mode}) + snapshot routine")
    r = until_pass(["tools/rgb_overview_apply.py", a.mode], "overview")
    if r is not True:
        sys.exit("STOP: overview install failed - switch the deck off and on, then install again (once).")
    print("2b  read-only survey of the version-switch + settings code area")
    import vredirect as VR
    import mysettings as MSET
    import perform_pads as PP
    # ONE read session for both areas (was ~11 sessions x 30 s pacing)
    out = run(["tools/deck_zero_survey.py",
               f"{VR.VCAVE:x}:{MSET.MSEND - VR.VCAVE:x}",
               f"{PP.PC0:x}:{PP.PEND - PP.PC0:x}"])
    if ("ALL ZERO" not in out or out.count("ALL ZERO") < 2) and "nonzero" not in out.lower():
        print("    no clean answer from the deck - retrying that check once", flush=True)
        out = run(["tools/deck_zero_survey.py",
                   f"{VR.VCAVE:x}:{MSET.MSEND - VR.VCAVE:x}",
                   f"{PP.PC0:x}:{PP.PEND - PP.PC0:x}"])
    if "ALL ZERO" not in out or "nonzero" in out.lower():
        for l in [l for l in out.strip().splitlines() if l.strip()][-3:]:
            print("    (deck said) " + l.strip()[:160], flush=True)
        sys.exit("STOP: safety check of the mod area failed (memory not "
                 "empty, or the USB link dropped) - nothing more installed." + POWER)
    print("4/5 EJECT THE USB STICK from the deck now (no track loaded).")
    print("    Waiting for the deck to report no track ...", flush=True)
    while True:
        out = run(["tools/rgb_detail_apply.py"])
        if "REFUSED" not in out:
            break
        time.sleep(15)
    if "RESULT: PASS" not in out:
        print("5/5 centre waveform")
        r = until_pass(["tools/rgb_detail_apply.py"], "centre")
        if r is not True:
            sys.exit("STOP: centre install failed - switch the deck off and on, then install again (once).")
    if a.no_linkrgb or a.mode == "blue":
        print("5c  colour waveforms over LINK skipped")
    else:
        # 2026-11-29 (PR #18, paulposada): a deck that loads its track over
        # Pro DJ Link fetches that track's colour sections from the other
        # deck's stick; also keeps SEARCH/BROWSE from ever showing another
        # track's colours on the deck with the stick. Needs 2/5 + 5/5.
        print("5c  colour waveforms over Pro DJ Link")
        r = until_pass(["tools/linkrgb_apply.py"], "link colours")
        if r is not True:
            sys.exit("STOP: LINK colour install failed - switch the deck off and on, then install again (once).")
    print("5b  stems version switching (per-stem deck file) -- always on")
    r = until_pass(["tools/vredirect_apply.py"], "versions")
    if r is not True:
        sys.exit("STOP: version-switch install failed - switch the deck off and on, then install again (once).")
    # 1.0: no MY SETTINGS rows any more -- every mod setting lives in the
    # stock UTILITY list (5u); its state bytes are the same RAM (zero on a
    # fresh deck = mods on, stock brake, gate off)
    print("5u  UTILITY rows (hold MENU: MODS, WAVEFORM, BRAKE, GATE, THEME)")
    r = until_pass(["tools/utility_apply.py"], "utility")
    if r is not True:
        sys.exit("STOP: UTILITY rows install failed - switch the deck off and on, then install again (once).")
    if a.no_pads:
        print("5d  PERFORM pads skipped (not selected)")
    else:
        print("5d  PERFORM pads (keep the PERFORM screen closed)")
        pp = ["tools/perform_pads_apply.py"]
        if not a.keyshift:
            pp.append("--hide-ks")       # no KEY SHIFT tab without the mod
        if a.touchfx:
            pp.append("--fx-word")       # TOUCH FX owns the key/effect word
        if a.no_stems:
            pp.append("--hide-stems")    # no STEMS tab without the mod
        r = until_pass(pp, "perform")
        if r is not True:
            sys.exit("STOP: PERFORM pads install failed - switch the deck off and on, then install again (once).")
        if a.no_hotcues:
            print("5f  8 hot cue pages skipped (not selected)")
        else:
            print("5f  8 hot cue pages (PERFORM > swipe across the A B C pads)")
            r = until_pass(["tools/hotcue8_apply.py", "--precheck"], "hotcues")
            if r is not True:
                sys.exit("STOP: hot cue pages install failed - power-cycle "
                         "the deck.")
            # 2026-11-13: swipe across the pads to page (tools/hcpad, like the
            # BEAT JUMP row); a tap plays the cue on lift, a hold at once
            out = run(["tools/hcpad_apply.py", "--survey"])
            if "SURVEY OK" not in out:
                print("    hot cue swipe area not empty on this deck - skipped "
                      "(tap the HOT CUE tab to page instead)")
            else:
                r = until_pass(["tools/hcpad_apply.py"], "hcpad")
                if r is not True:
                    sys.exit("STOP: hot cue swipe install failed - power-cycle "
                             "the deck.")
        if a.no_stems:
            print("5g  live stems skipped (not selected)")
        else:
            print("5g  live stems (PERFORM > STEMS mutes / solos STEMS files)")
            r = until_pass(["tools/stems_apply.py"], "stems")
            if r is not True:
                sys.exit("STOP: stems install failed - switch the deck off and on, then install again (once).")
    if a.no_themes:
        print("5e  theme switching skipped (not selected)")
    else:
        print("5e  theme switching (UTILITY > THEME)")
        r = until_pass(["tools/theme_switch_apply.py", "--precheck"], "themes")
        if r is not True:
            sys.exit("STOP: theme install failed - switch the deck off and on, then install again (once).")
    if not a.brake or a.brake == 1:
        print("5v  vinyl brake length skipped (opt-in: --brake X)")
    else:
        print(f"5v  vinyl brake length x{a.brake:g}")
        r = until_pass(["tools/brake_length_apply.py", "--scale", f"{a.brake:g}"],
                       "brake")
        if r is not True:
            print("    vinyl brake length not changed (everything else is "
                  "installed); tell Claude what it printed.")
    if not a.mkfont:
        print("5n  1000MK2 font skipped (opt-in: --mkfont)")
    else:
        import mkfont as MF
        if not os.path.exists(MF.MK2_IMG):
            print(f"5n  1000MK2 font skipped: no 1000MK2 firmware image at {MF.MK2_IMG}")
        else:
            print("5n  1000MK2 font (read-only area check, then install)")
            out = run(["tools/mkfont_apply.py", "--survey"])
            if "RESULT: PASS" not in out:
                print("    font not installed: the deck uses that memory (everything else is installed)")
            else:
                r = until_pass(["tools/mkfont_apply.py"], "font")
                if r is not True:
                    print("    font not installed (everything else is); tell Claude what it printed.")
    if not a.fps30:
        print("5r  30 fps screen skipped (opt-in: --fps30)")
    else:
        print("5r  30 fps screen")
        r = until_pass(["tools/fps30.py"], "30 fps")
        if r is not True:
            print("    screen left at 20 fps (everything else is installed); "
                  "tell Claude what it printed.")
    if not a.phasemeter or a.no_pads:
        print("5m  phase meter skipped (opt-in: --phasemeter, needs the pads)")
    else:
        print("5m  Type 1 phase meter (read-only area check, then install)")
        out = run(["tools/phasemeter_apply.py", "--survey"])
        if "SURVEY OK" not in out:
            print("    phase meter area not empty on this deck - skipped "
                  "(everything else is installed)")
        else:
            r = until_pass(["tools/phasemeter_apply.py"], "phasemeter")
            if r is not True:
                sys.exit("STOP: phase meter install failed - switch the deck off and on, then install again (once).")
    if not a.keyshift:
        print("5k  real-time key shift skipped (opt-in: --keyshift)")
    elif both:
        print("5k  real-time key shift: carried by the TOUCH FX engine (5x)")
    else:
        # 2026-10-18: NO-RESET route (tools/keyshift_hot_apply.py, ksh.c):
        # the reload route (keyshift_dsp_apply.py) failed on hardware in
        # every context; this one patches the running chip over the host
        # port after a read-only check, so the sound never stops.
        print("5k  real-time key shift (stick still OUT; no chip restart)")
        r = until_pass(["tools/keyshift_hot_apply.py", "--probe"], "keyshift probe")
        if r is not True:
            sys.exit("STOP: key-shift probe failed (read-only: nothing was "
                     "changed on the audio chip) - everything else is "
                     "installed; tell Claude what it printed.")
        r = until_pass(["tools/keyshift_hot_apply.py"], "keyshift")
        if r is not True:
            sys.exit("STOP: key shift install failed - power-cycle the deck "
                     "(everything installed before it is fine after a re-run).")
    fx_screen = a.touchfx
    if not a.touchfx:
        print("5x  TOUCH FX skipped (opt-in: --touchfx)")
    else:
        print("5x  TOUCH FX engine (stick still OUT; no chip restart)")
        r = until_pass(["tools/keyshift_hot_apply.py", "--engine", "fx", "--probe"],
                       "fx engine probe")
        if r is not True:
            sys.exit("STOP: FX engine probe failed (read-only: nothing was "
                     "changed on the audio chip) - everything else is "
                     "installed; tell Claude what it printed.")
        r = until_pass(["tools/keyshift_hot_apply.py", "--engine", "fx"], "fx engine")
        if r is not True:
            sys.exit("STOP: FX engine install failed - power-cycle the deck "
                     "(everything installed before it is fine after a re-run).")
        print("5x  TOUCH FX screen (read-only area check, then install)")
        out = run(["tools/touchfx_apply.py", "--survey"])
        if "SURVEY OK" not in out:
            # 2026-11-22 (tester: "TOUCH FX disappears, leaving HOT CUE /
            # BEAT JUMP / blank / STEMS"): this used to print one line and
            # carry on, so the install "finished" with an empty tab slot.
            fx_screen = False
            print("    WARNING: TOUCH FX NOT INSTALLED -- the deck's memory "
                  "where its screen goes is in use on this deck, so the "
                  "screen was skipped (nothing was written there). The "
                  "PERFORM tab slot under BEAT JUMP stays EMPTY. Switch the "
                  "deck off and on and install again; if this line comes "
                  "back, send the install log.", flush=True)
        else:
            r = until_pass(["tools/touchfx_apply.py", "--engine-ok"] + (["--no-fxrow"] if a.no_fxrow else []), "touchfx")
            if r is not True:
                sys.exit("STOP: TOUCH FX screen install failed - switch the "
                         "deck off and on, then install again (once).")
    if a.no_themes:
        print("5l  light add-on skipped (needs theme switching)")
    else:
        # the LIGHT theme's tables rode the normal 5e install; this adds the
        # rest of the screen (text ink, waveform window, clear fills) and
        # arms the pads' + phase meter's light palettes when they are in
        print("5l  light add-on (UTILITY > THEME > LIGHT)")
        out = run(["tools/lighttext_apply.py", "--survey"])
        if "SURVEY OK" not in out:
            print("    light area not empty on this deck - skipped "
                  "(everything else is installed)")
        else:
            r = until_pass(["tools/lighttext_apply.py"], "light")
            if r is not True:
                sys.exit("STOP: light add-on install failed - switch the "
                         "deck off and on, then install again (once).")
    if not a.trackfilter:
        print("5t  track filter skipped (opt-in: --trackfilter)")
    else:
        # LAST of the screen mods: its filter screen + header button chain
        # in FRONT of the flush and hit-tester hooks, and the other
        # installers only accept the heads they know
        print("5t  TRACK FILTER (read-only area check, then install)")
        out = run(["tools/trackfilter_apply.py", "--survey"])
        if "SURVEY OK" not in out:
            print("    WARNING: TRACK FILTER NOT INSTALLED -- its memory is in "
                  "use on this deck (nothing was written there); the UTILITY "
                  "filter rows say NOT INSTALLED. Everything else is installed.",
                  flush=True)
        else:
            r = until_pass(["tools/trackfilter_apply.py"], "trackfilter")
            if r is not True:
                sys.exit("STOP: track filter install failed - switch the deck "
                         "off and on, then install again (once).")
    # 5y after 5t: it chains in front of the flush AND touch hooks, and the
    # track filter installer only accepts the heads it knows
    if a.no_titlekey or a.no_pads or not (a.keyshift or a.touchfx):
        print("5y  title-bar key + double-tap MT skipped (needs pads + key shift)")
    else:
        print("5y  title-bar key + double-tap MASTER TEMPO (area check, then install)")
        out = run(["tools/titlekey_apply.py", "--survey"])
        if "SURVEY OK" not in out:
            print("    WARNING: title-bar key NOT installed -- its memory is in "
                  "use on this deck (nothing was written there). Everything "
                  "else is installed.", flush=True)
        else:
            r = until_pass(["tools/titlekey_apply.py"], "titlekey")
            if r is not True:
                sys.exit("STOP: title-bar key install failed - switch the deck "
                         "off and on, then install again (once).")
    # 5p instant doubles: in front of the title key, behind the beat-jump retry
    if a.no_doubles:
        print("5p  instant doubles skipped")
    else:
        print("5p  instant doubles (area check, then install)")
        out = run(["tools/doubles_apply.py", "--survey"])
        if "SURVEY OK" not in out:
            print("    WARNING: instant doubles NOT installed -- its memory is in "
                  "use on this deck (nothing was written there). Everything "
                  "else is installed.", flush=True)
        else:
            r = until_pass(["tools/doubles_apply.py"], "doubles")
            if r is not True:
                sys.exit("STOP: instant doubles install failed - switch the deck "
                         "off and on, then install again (once).")
    if a.pairs and a.trackfilter:
        print("5t  tracks you mixed before, for SMART")
        if until_pass(["tools/pairs_apply.py", a.pairs], "pairs") is not True:
            print("    WARNING: not installed; SMART works without it", flush=True)
    if a.energy and a.trackfilter:
        print("5t  how much each track drives, for SMART")
        if until_pass(["tools/pairs_apply.py", a.energy], "energy") is not True:
            print("    WARNING: not installed; SMART works without it", flush=True)
    # 5s set helpers: in front of instant doubles
    if not a.assist:
        print("5s  set helpers skipped (not selected)")
    else:
        print("5s  set helpers (area check, then install)")
        out = run(["tools/assist_apply.py", "--survey"])
        if "SURVEY OK" not in out:
            print("    WARNING: set helpers NOT installed -- their memory is in "
                  "use on this deck (nothing was written there). Everything "
                  "else is installed.", flush=True)
        else:
            r = until_pass(["tools/assist_apply.py", "--opts", str(a.assist)], "assist")
            if r is not True:
                sys.exit("STOP: the set helpers did not install - switch the deck "
                         "off and on, then install again (once).")
    # 5o set recorder: behind the beat-jump retry, in front of everything else
    if not a.setrec:
        print("5o  set recorder skipped (not selected)")
    else:
        print("5o  set recorder (area check, then install)")
        out = run(["tools/setrec_apply.py", "--survey"])
        if "SURVEY OK" not in out:
            print("    WARNING: set recorder NOT installed -- its memory is in "
                  "use on this deck (nothing was written there). Everything "
                  "else is installed.", flush=True)
        elif until_pass(["tools/setrec_apply.py"], "set recorder") is not True:
            sys.exit("STOP: the set recorder did not install - switch the deck "
                     "off and on, then install again (once).")
    # 5j beat-jump retry (GitHub #20): after 5y/5t (it chains in front of the
    # touch hook; those installers only accept heads they know), before 5w
    if a.no_pads or a.no_bjqueue:
        print("5j  beat-jump retry skipped")
    else:
        print("5j  beat-jump retry (area check, then install)")
        out = run(["tools/bjqueue_apply.py", "--survey"])
        if "SURVEY OK" not in out:
            print("    WARNING: beat-jump retry NOT installed -- its memory is in "
                  "use on this deck (nothing was written there). Everything "
                  "else is installed.", flush=True)
        else:
            r = until_pass(["tools/bjqueue_apply.py"], "bjqueue")
            if r is not True:
                sys.exit("STOP: beat-jump retry install failed - switch the deck "
                         "off and on, then install again (once).")
    # 5q BPM + key in the lists: draws on the finished list, so behind every
    # other screen mod and before the look (5w), which goes in front of all
    if a.no_listinfo:
        print("5q  BPM + key in the track lists skipped")
    else:
        print("5q  BPM + key in the track lists (area check, then install)")
        out = run(["tools/listinfo_apply.py", "--survey"])
        if "SURVEY OK" not in out:
            print("    WARNING: BPM + key in the lists NOT installed -- its memory is in "
                  "use on this deck (nothing was written there). Everything "
                  "else is installed.", flush=True)
        else:
            r = until_pass(["tools/listinfo_apply.py"], "listinfo")
            if r is not True:
                sys.exit("STOP: the track-list install failed - switch the deck "
                         "off and on, then install again (once).")
    # 2026-11-03 deck: FLAC used to sit in the middle and its "a track is
    # loaded" refusal ended the whole run -> the phase meter, TOUCH FX and
    # the light add-on were never installed (LIGHT = white text on a light
    # screen). FLAC is now LAST and a FLAC problem never stops the rest.
    flac_ok = True
    # 5w after every other screen mod: it must be FIRST on the display, text
    # and touch hooks, and no other installer knows its entry
    if not a.look or a.look == "classic":
        print("5w  new screen look skipped (the deck keeps its own)")
    else:
        print("5w  new screen look (memory check, then install)")
        r = until_pass(["tools/viewengine_apply.py", "--screen", a.look], "look")
        if r is not True:
            sys.exit("STOP: the new screen look did not install - everything "
                     "before it works. To try again: switch the deck off and "
                     "on, then install again.")
    if a.no_flac:
        print("5h  FLAC skipped (not selected)")
    else:
        print("5h  FLAC playback (keep the USB stick OUT until the end)")
        fa = ["tools/flac_apply.py"] + (["--no-opus"] if a.no_opus else [])
        r = until_pass(fa, "flac")
        t_wait = time.time()
        while r == "refused" and time.time() - t_wait < 600:
            print("    A track is loaded: TAKE THE USB STICK OUT of the deck. "
                  "Waiting (up to 10 min) ...", flush=True)
            time.sleep(20)
            r = until_pass(fa, "flac")
        if r is not True:
            flac_ok = False
            print("    FLAC NOT installed -- everything else IS installed "
                  "and working. (FLAC needs the stick out of the deck.)",
                  flush=True)
    # last: the deck applies these like a hand-made choice (a theme recolours
    # the artwork), which no installer after it could still check against
    if not a.start:
        print("5z  starting settings skipped (UTILITY defaults)")
    else:
        print(f"5z  starting settings ({a.start})")
        r = until_pass(["tools/start_settings.py", a.start, "--mode", a.mode], "settings")
        if r is not True:
            print("    WARNING: starting settings NOT set -- everything else is "
                  "installed; pick them in UTILITY.", flush=True)
    print(f"DONE in {(time.time() - t0) / 60:.0f} min: insert the stick and "
          f"load a track. Waveform = {a.mode}; PERFORM has BEAT JUMP / "
          f"HOT CUE{' / KEY SHIFT' if a.keyshift else ''}"
          f"{'' if a.no_stems else ' / STEMS'}{' / TOUCH FX' if fx_screen else ''}; hold MENU > UTILITY (scroll to "
          f"the end) has the mod settings."
          + ("" if flac_ok else " (FLAC was NOT installed.)")
          + (" (TOUCH FX was NOT installed -- see the WARNING above.)"
             if a.touchfx and not fx_screen else ""))
    print("If the stick was in the deck at any point during the install: "
          "eject it and put it back once, so the deck re-reads the file "
          "types (otherwise FLAC/Opus files still show 'unsupported').")


if __name__ == "__main__":
    main()
