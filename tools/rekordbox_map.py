#!/usr/bin/env python3
"""rekordbox_map.py [OUT.csv] [--check] -- rekordbox MIDI mapping for the XDJ-700.

Lets two XDJ-700s (in CONTROL MODE > USB MIDI) drive rekordbox on a laptop,
with rekordbox's own STEMS on the BEAT LOOP pads:
    1/2 = VOCAL   1 = INST   2 = BASS   4 = DRUMS   (mute or solo: rekordbox's
    Preferences > Extensions > STEMS > ACTIVE STEM), 8 = 4-beat loop, 16 = 8-beat loop.

Messages: the XDJ-700 manual, "List of MIDI Messages" (pages 33-34). The column
layout and every function name come from rekordbox 7's own mapping files
(Resources/MidiMappings, e.g. PIONEER XDJ-RX MIDI, which shares the player's
message numbers). deck1/deck2 = MIDI channel 1/2: set the second player to
MIDI CHANNEL 2 in UTILITY. No deck firmware is touched.

--check compares against the manual table below and, when rekordbox is
installed, against the function names rekordbox ships."""
import glob, os, sys

NAME = "XDJ-700 MIDI"            # the player's USB MIDI interface name (firmware string)

# (rekordbox function, control name, type, input, comment, output?, option)
# input = status + data byte as in the manual (n = channel, added per deck)
ROWS = [
    ("# Browser",),
    ("Browse", "Browse", "Rotary", "B04F", "Rotary selector: move in the list", 0, "Value=130"),
    ("Forward", "Browse+Press", "Button", "9033", "Rotary selector push: open folder", 0, ""),
    ("Back", "Back", "Button", "9032", "BACK: close folder", 0, ""),
    ("Load", "Load", "Button", "9030", "TAG TRACK: load the selected track to this deck", 0, ""),
    ("# Deck",),
    ("PlayPause", "PlayPause", "Button", "9000", "Play/Pause", 1, "Fast;Priority=50"),
    ("Cue", "Cue", "Button", "9001", "Cue", 1, "Fast;Priority=50"),
    ("SearchFwd", "SearchFwd", "Button", "9002", "Search forward", 0, ""),
    ("SearchRev", "SearchRev", "Button", "9003", "Search back", 0, ""),
    ("TrackNext", "TrackNext", "Button", "9004", "Track search next", 0, ""),
    ("TrackPrev", "TrackPrev", "Button", "9005", "Track search back", 0, ""),
    ("LoopIn", "LoopIn", "Button", "9006", "Loop in", 1, "Fast"),
    ("LoopOut", "LoopOut", "Button", "9007", "Loop out", 1, "Fast"),
    ("ReloopExit", "ReloopExit", "Button", "9008", "Reloop/Exit", 1, "Fast"),
    ("Quantize", "Quantize", "Button", "9009", "Quantize on/off", 0, ""),
    ("Memory", "Memory", "Button", "900A", "Memory", 0, ""),
    ("CallNext", "CallNext", "Button", "900B", "Call next", 0, ""),
    ("CallPrev", "CallPrev", "Button", "900C", "Call previous", 0, ""),
    ("Delete", "Delete", "Button", "900D", "Delete", 0, ""),
    ("TimeMode", "TimeMode", "Button", "900E", "Time mode", 0, ""),
    ("TempoRange", "TempoRange", "Button", "9010", "Tempo range", 0, ""),
    ("MasterTempo", "MasterTempo", "Button", "9011", "Master tempo on/off", 1, ""),
    ("Vinyl", "Vinyl", "Button", "9012", "JOG MODE: vinyl on/off", 1, ""),
    ("PAD1_HotCue", "PAD1.HotCue.Call", "Pad", "9018", "HOT CUE A", 1, "Fast"),
    ("PAD2_HotCue", "PAD2.HotCue.Call", "Pad", "9019", "HOT CUE B", 1, "Fast"),
    ("PAD3_HotCue", "PAD3.HotCue.Call", "Pad", "901A", "HOT CUE C", 1, "Fast"),
    ("Master", "Master", "Button", "901E", "Master on/off", 1, ""),
    ("Sync", "Sync", "Button", "901F", "Sync on/off", 1, "Blink=600"),
    ("JogTouch", "JogTouch", "JogTouch", "9020", "Jog touch", 0, "RO"),
    ("Reverse", "Reverse", "Button", "9021", "Reverse", 1, "Fast"),
    ("Slip", "Slip", "Button", "902D", "Slip on/off", 1, ""),
    ("JogScratch", "JogScratch", "JogRotate", "B010", "Jog (touched): scratch", 0, "RO"),
    ("JogPitchBend", "JogPitchBend", "JogRotate", "B010", "Jog (touched): pitch bend", 0, "RO"),
    ("WheelPitchBend", "WheelPitchBend", "JogRotate", "B030", "Jog ring: pitch bend", 0, "RO"),
    ("TempoSlider", "TempoSlider", "KnobSliderHiRes", "B01D", "Tempo slider", 0, "Fast"),
    ("NeedleSearch", "NeedleSearch", "Value", "B01C", "Needle search", 0, ""),
    ("# Stems (BEAT LOOP pads)",),
    ("ActivePartVocal", "ActivePartVocal", "Button", "9027", "BEAT LOOP 1/2: VOCAL", 1, "Fast"),
    ("ActivePartInst", "ActivePartInst", "Button", "9028", "BEAT LOOP 1: INST", 1, "Fast"),
    ("ActivePartBass", "ActivePartBass", "Button", "9029", "BEAT LOOP 2: BASS", 1, "Fast"),
    ("ActivePartDrums", "ActivePartDrums", "Button", "902A", "BEAT LOOP 4: DRUMS", 1, "Fast"),
    ("BeatLoop4", "BeatLoop4", "Button", "902B", "BEAT LOOP 8: 4-beat loop", 1, ""),
    ("BeatLoop8", "BeatLoop8", "Button", "902C", "BEAT LOOP 16: 8-beat loop", 1, ""),
]

# the manual's table (XDJ-700 operating instructions p. 33-34): data byte -> control
MANUAL_NOTES = {0x00: "PLAY/PAUSE", 0x01: "CUE", 0x02: "SEARCH FWD", 0x03: "SEARCH REV",
                0x04: "TRACK SEARCH NEXT", 0x05: "TRACK SEARCH REV", 0x06: "LOOP IN",
                0x07: "LOOP OUT", 0x08: "RELOOP", 0x09: "QUANTIZE", 0x0A: "MEMORY",
                0x0B: "CALL NEXT", 0x0C: "CALL PREV", 0x0D: "DELETE", 0x0E: "TIME/A.CUE",
                0x10: "TEMPO RANGE", 0x11: "MASTER TEMPO", 0x12: "JOG MODE", 0x18: "HOT CUE A",
                0x19: "HOT CUE B", 0x1A: "HOT CUE C", 0x1C: "HOT CUE REC", 0x1D: "HOT CUE CALL",
                0x1E: "MASTER", 0x1F: "SYNC", 0x20: "JOG TOUCH", 0x21: "REVERSE",
                0x22: "VINYL BRAKE", 0x27: "BEAT LOOP 1/2", 0x28: "BEAT LOOP 1",
                0x29: "BEAT LOOP 2", 0x2A: "BEAT LOOP 4", 0x2B: "BEAT LOOP 8",
                0x2C: "BEAT LOOP 16", 0x2D: "SLIP", 0x30: "TAG TRACK", 0x32: "BACK",
                0x33: "ROTARY SELECTOR PUSH"}
MANUAL_CC = {0x10: "JOG (TOUCH)", 0x1D: "TEMPO SLIDER", 0x30: "JOG RING",
             0x4F: "ROTARY SELECTOR", 0x1C: "NEEDLE"}

RB = "/Applications/rekordbox 7/rekordbox.app/Contents/Resources/MidiMappings"


def build():
    out = [f"@file,1,{NAME}",
           "#name,function,type,input,deck1,deck2,deck3,deck4,output,deck1,deck2,deck3,deck4,option,comment",
           "," * 14]
    for r in ROWS:
        if len(r) == 1:
            out.append(r[0] + "," * 14); continue
        fn, ctl, typ, inp, com, led, opt = r
        decks = "0,1,2,3"
        if inp in ("B04F", "9033", "9032"):           # browser: any player
            decks = ",,,"
        o = f"{inp},{decks}" if led and decks != ",,," else ",,,,"
        out.append(f"{fn},{ctl},{typ},{inp},{decks},{o},{opt},{com}")
    return "\r\n".join(out) + "\r\n"


def check():
    bad = []
    for r in ROWS:
        if len(r) == 1: continue
        st, db = int(r[3][:2], 16) >> 4, int(r[3][2:], 16)
        table = MANUAL_NOTES if st == 9 else MANUAL_CC if st == 0xB else {}
        if db not in table: bad.append(f"{r[0]}: {r[3]} is not in the XDJ-700 manual")
    names = set()
    for f in glob.glob(os.path.join(RB, "*.midi.csv")):
        for line in open(f, encoding="utf-8", errors="replace"):
            p = line.strip().split(",")
            if len(p) > 3 and p[0] and not p[0].startswith(("#", "@")):
                names.add((p[0], p[2]))
    if names:
        for r in ROWS:
            if len(r) > 1 and (r[0], r[2]) not in names:
                bad.append(f"{r[0]} ({r[2]}) is not a function/type rekordbox uses")
    else:
        print("  (rekordbox not installed here: names not checked)")
    lines = build().split("\r\n")
    widths = {len(l.split(",")) for l in lines[1:] if l}
    if widths != {15}: bad.append(f"rows have {widths} columns, want 15")
    for b in bad: print("  BAD", b)
    print("RESULT:", "PASS" if not bad else "FAIL")
    return not bad


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--check" in sys.argv: sys.exit(not check())
    path = args[0] if args else os.path.join("studio", "assets", "rekordbox", f"{NAME}.midi.csv")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    open(path, "w", newline="").write(build())
    print("wrote", path)
