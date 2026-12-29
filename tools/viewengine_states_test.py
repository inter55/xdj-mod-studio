#!/usr/bin/env python3
"""viewengine_states_test.py [VIEW] -- EMULATOR: our screens in the awkward
moments (2026-12-13): nothing loaded, load error, stick pulled out while
playing (EMERGENCY LOOP), button lights under every kind of colour theme, a
track without our waveform data right after one with it (LINK), a very long
track, foreign letters in the title. NOBUILD=1 = use the engine as built."""
import os, re, subprocess, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
import numpy as np                           # noqa: E402
from emu.machine import Machine              # noqa: E402
from emu import panl                         # noqa: E402
from ghosttap_emu import fb_png              # noqa: E402
import viewstyles as VS, emuinst                      # noqa: E402
V = (sys.argv[1] if len(sys.argv) > 1 else "1500x").replace("cdj-", "")
if not os.environ.get("NOBUILD"):
    subprocess.run(["sh", "tools/viewengine/build.sh"], check=True, stdout=subprocess.DEVNULL)
bad = []
PREVIEW, CTX, TITLE = 0x0BA3BCCC, 0x09826BE4, 0x09D283E0


def chk(ok, what):
    print("  ok  " if ok else "FAIL  ", what, flush=True)
    if not ok: bad.append(what)


def deck(snap):
    m = Machine.load(snap); s = emuinst.install(m.mem, V)
    return m, m.mem, s, (lambda n: m.cpu.run(limit=int(n))), (lambda n: fb_png(m, f"screenshots/viewengine/state_{V}_{n}.png"))


SHORT = os.environ.get("MSG")                # only the messages
# --- stick stopped / pulled while paused (GitHub #20): back to the empty screen
m, mem, s, run, shot = deck("cache/user_icbto_playing.pkl")
run(60e6); mem.dev.panel_frame = panl.build_frame(keys=["PlayPause"]); run(14e6); mem.dev.panel_frame = panl.build_frame(); run(60e6)
h0 = mem.r32(s["ve_nlhid"]) if "ve_nlhid" in s else 0
mem.dev.usb.unplug(); run(300e6); shot("stopped")
chk(mem.r32(0x0BA3C050) == 0 and "ve_nlhid" in s and mem.r32(s["ve_nlhid"]) > h0,
    "stick stopped while paused: the look shows no track any more")
# the same with BROWSE open: the deck itself doesn't redraw its title there
m, mem, s, run, shot = deck("cache/user_icbto_playing.pkl")
_nm = {x.split()[2]: int(x.split()[0], 16) for x in subprocess.run(["work/sh-tools/bin/sh-elf-nm", "build/viewengine/ve.elf"], capture_output=True, text=True).stdout.splitlines() if len(x.split()) == 3}
for k, w in (("PlayPause", 60e6), ("Browse", 200e6)):
    mem.dev.panel_frame = panl.build_frame(keys=[k]); run(14e6); mem.dev.panel_frame = panl.build_frame(); run(w)
c0 = mem.r32(_nm["_no_trk"]); mem.dev.usb.unplug(); run(400e6); shot("stopped_browse")
chk(c0 == 0 and mem.r32(0x0BA371D4) == 2 and mem.r32(_nm["_no_trk"]) == 1 and mem.r32(_nm["_art_have"]) == 0,
    "the same with BROWSE open: name and cover go")
# --- nothing loaded / a load error
m, mem, s, run, shot = deck("cache/emu_mainscreen.pkl")
run(150e6); shot("notrack")
chk(mem.r32(s["ve_draws"]) > 20 and mem.r32(s["ve_warn_sz"]) == 0x02100033 and ("ve_nlhid" not in s or mem.r32(s["ve_nlhid"]) > 0),
    "nothing loaded: the deck's flashing 'Not Loaded.' line is left out (title says it)")
m, mem, s, run, shot = deck("cache/app_fail.pkl")
run(60e6); shot("error")
print("  load error: track id", hex(mem.r32(0x09D246D4)), "len", hex(mem.r32(0x0BA3C050)), "hidden", mem.r32(s["ve_nlhid"]) if "ve_nlhid" in s else "-")
chk(mem.r32(s["ve_warn"]) > 0, "load error: message window + red line show")

if SHORT:
    m, mem, s, run, shot = deck("cache/user_icbto_playing.pkl")
    run(60e6); mem.dev.usb.unplug(); run(90e6); shot("emergency"); run(100e6); shot("emergency2")
    chk(mem.r32(s["ve_wins"]) > 0, "window in the look's colour")
    sys.exit(bool(bad))
# --- playing
m, mem, s, run, shot = deck("cache/user_icbto_playing.pkl")
run(120e6)
chk(mem.r32(s["ve_ok7"]) > 1000 and mem.r32(s["ve_ok6"]) > 100 and mem.r32(s["ve_warn"]) == 0, "track: own waveforms, no warning")
# foreign letters
keep = [mem.r16(TITLE + 2 * i) for i in range(64)]
for i, c in enumerate("Beyoncé – Żółć Straße Мой «Øre» ’n Ætt\0"): mem.w16(TITLE + 2 * i, ord(c))
run(20e6); shot("letters")
# the two places and two text kinds the deck keeps a title in (WAV/AIFF, MP3; UTF-16, 8-bit)
from PIL import Image                                       # noqa: E402


import subprocess
WT = next(int(x.split()[0], 16) for x in subprocess.run(["work/sh-tools/bin/sh-elf-nm", "build/viewengine/ve.elf"], capture_output=True, text=True).stdout.splitlines() if x.endswith(" _wt"))


def top(where, enc, who="Zed Quill"):
    """the loaded track's own name (as in the deck's title bar: only then a tag counts) + an artist"""
    name = "".join(chr(c) for c in iter(lambda k=iter(range(48)): mem.r16(WT + 2 * next(k)), 0))
    for i in range(128):                     # title and artist of both places empty
        for a in (TITLE, 0x09D2934C): mem.w8(a + i, 0); mem.w8(a + 0x200 + i, 0)
    for k in (0, 4): mem.w32(0x09D29164 + k, mem.r32(0x09D246CC + k))
    for off, t in ((0, name), (0x200, who)):
        for i, b in enumerate(t.encode(enc)): mem.w8(where + off + i, b)
    mem.w32(0x09D2916C, 1 if where == 0x09D2934C else 11)      # file type: MP3 / WAV says which place is the track's
    run(20e6); shot("tag")
    a = np.asarray(Image.open(f"screenshots/viewengine/state_{V}_tag.png").convert("RGB"))[0:43].astype(int)
    a[1, 1] = 0                              # (the engine's own marker dot)
    return a


U, B = "utf-16le", "latin1"
a0, none = top(TITLE, U), top(TITLE, U, "")
a1, a2, a3 = top(TITLE, B), top(0x09D2934C, U), top(0x09D2934C, B)
for x in (a1, a2, a3):
    if not np.array_equal(a0, x): yy, xx = np.where((a0 != x).any(-1)); print("  differs at x", xx.min(), xx.max(), "y", yy.min(), yy.max())
print("  artist changes", int((a0 != none).any(-1).sum()), "px")
chk((np.any(a0 != none) or V in ("3000", "1500x", "minimal", "club", "retro")) and all(np.array_equal(a0, x) for x in (a1, a2, a3)), "title: WAV or MP3, UTF-16 or 8-bit tag = the same picture")
for i in range(128): mem.w8(0x09D2934C + i, 0)
for i, c in enumerate(keep): mem.w16(TITLE + 2 * i, c)
src = open("tools/viewengine/ve.c").read()
fn = re.search(r"static int plain\(.*?\n}\n", src, re.S).group(0)
T = os.environ.get("TMPDIR", "/tmp")
open(T + "/plain.c", "w").write("#include <stdio.h>\n#include <wchar.h>\ntypedef unsigned short u16;\n" + fn +
    "int main(){u16 t[]={0x42,0xE9,0x2013,0x17B,0xF3,0x142,0x107,0xDF,0x41C,0x43E,0x439,0xAB,0xD8,0xC6,0x178,0x17F,0x149,0x444,0x429,0x4E2D,0};"
    "char o[99];int k=0;for(int i=0;t[i];i++)k+=plain(t[i],o+k,98-k);o[k]=0;puts(o);for(int c=0;c<65536;c++){for(int r=1;r<4;r++){char q[9]={0,0,0,0,0,0,0,0,0};int n=plain(c,q,r);"
    "if(n>r||n<0){puts(\"BAD\");return 1;}for(int j=0;j<n;j++)if(q[j]<32||q[j]>126){printf(\"BAD %x\",c);return 1;}}}return 0;}")
subprocess.run(["cc", "-w", "-o", T + "/plain", T + "/plain.c"], check=True)
o = subprocess.run([T + "/plain"], capture_output=True, text=True).stdout.strip()
chk(o == 'Be-ZolcssMoy"OAEYsnfSCH?', f"letters folded: {o}")

# button lights, stock colours and the LIGHT / hot-pink themes
R = VS.layout(V)
blob = mem.r32(s["ve_blob"]); ctl = blob + mem.r32(blob + 44)
zone = {mem.r8(ctl + 4 + 24 * i): i for i in range(mem.r32(ctl))}
lit = lambda z: mem.r8(s["ve_ctl_lit"] + zone[z])          # noqa: E731


def tap(r):
    mem.dev.panel_frame = panl.build_frame(touch=((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)); run(14e6)
    mem.dev.panel_frame = panl.build_frame(); run(60e6)


import theme_switch as TS, theme_deck as TD                 # noqa: E402
names = TS.default_names(); regs, S, Ds, _F = TS.tables(names); w0 = TD.stock_words()


def theme(n):
    t = w0 if n is None else TS.model_switch(w0, regs, S, Ds[names.index(n)])
    for a, b in regs:
        x = np.asarray(t[(a - 0x08000000) // 2:(b - 0x08000000) // 2], "<u2").tobytes() if a >= 0x08000000 else np.asarray(t[a:b], "<u2").tobytes()
        base = a if a >= 0x08000000 else 0x08000000 + 2 * a
        for i in range(0, len(x) & ~3, 4): mem.w32(base + i, int.from_bytes(x[i:i + 4], "little"))


q0 = lit(20)
for n in (None, "hot-pink", "light"):
    if n: theme(n); run(30e6)
    chk(lit(20) == 1 and lit(9) == 0 and lit(12) == 0 and lit(11) == 0 and lit(8) == 0, f"{n or 'stock'}: only QUANTIZE is lit")
    if 9 in zone and "slip" in R.have and mem.r8(ctl + 4 + 24 * zone[9] + 1) == 0:
        tap(R.have["slip"]); chk(lit(9) == 1, f"{n or 'stock'}: SLIP lights"); shot(f"slip_{n or 'stock'}")
        tap(R.have["slip"]); chk(lit(9) == 0, f"{n or 'stock'}: SLIP goes out")

# a long track: 90 minutes of colour data
import rgb_overview as RO
ctx = mem.r32(CTX); idx = ctx + 0x13B8
ent = [idx + 4 + 16 * i for i in range(mem.r32(idx))]
tag = lambda e: mem.r32(e + 4).to_bytes(4, "little").decode("latin1")       # noqa: E731
e5 = next(e for e in ent if tag(e) == "PWV5"); p5 = mem.r32(e5 + 12)
FREE = 0x0F400000
n = 150 * 5400; L = 24 + 2 * n
for i in range(0, 24, 4): mem.w32(FREE + i, mem.r32(p5 + i))
for i in range(4): mem.w8(FREE + 8 + i, L >> (24 - 8 * i) & 255)
for i in range(0, 2 * n, 4): mem.w32(FREE + 24 + i, 0x54FD54FD)
e7 = [e for e in ent if tag(e) == "PWV7"]
for e in e7: mem.w32(e + 4, 0)
len0 = mem.r32(0x0BA3C050); mem.w32(0x0BA3C050, 150 * 5400)      # (a waveform is only used if it is as long as the track)
mem.w32(e5 + 12, FREE); v0 = mem.r32(s["ve_trk_ver"]); mem.w32(s["ve_trk_hash"], 1)
run(160e6); shot("long")
chk(mem.r32(s["ve_src7"]) == 5 and 100000 < mem.r32(s["ve_ok7"]) <= 131072, f"90-minute track: {mem.r32(s['ve_ok7'])} columns kept")
v1 = mem.r32(s["ve_trk_ver"]); run(80e6)
print("  ver", v0, v1, mem.r32(s["ve_trk_ver"]))
chk(v0 < v1 == mem.r32(s["ve_trk_ver"]), "loaded once, not over and over")
mem.w32(e5 + 12, p5); mem.w32(0x0BA3C050, len0)

# LINK: another track's overview, this deck's cache does not match it
for i in range(0, 800, 2): mem.w8(PREVIEW + i, 3 + (i * 7) % 19)
run(400e6); p0 = mem.r32(s["ve_paintskip"]); run(60e6); shot("link")      # (ours stays up, empty, for 1.5 s after a change)
print("  ok7", mem.r32(s["ve_ok7"]), "src", mem.r32(s["ve_src7"]), mem.r32(s["ve_src6"]), "paintskip", p0, mem.r32(s["ve_paintskip"]), "same_fail", mem.r32(s["ve_same_fail"]), "slots", hex(mem.r32(RO.SLOT5)), hex(mem.r32(RO.SLOT4)))
c0 = mem.r32(s["ve_cols"]); run(60e6)            # until 2026-12-29 the deck's own blue-on-black picture was shown here
chk(mem.r32(s["ve_ok7"]) == 0 and mem.r32(s["ve_paintskip"]) > p0 and mem.r32(s["ve_cols"]) > c0, "LINK track without colours: the look draws the player's plain waveform")

# stick pulled out while playing
m, mem, s, run, shot = deck("cache/user_icbto_playing.pkl")
run(60e6); mem.dev.usb.unplug(); run(450e6); shot("emergency")
chk(mem.r32(s["ve_warn"]) > 0 and mem.r32(0x0B6C3D4C) == 1, "stick pulled: EMERGENCY LOOP + message show")
print("RESULT:", "PASS" if not bad else "FAIL: " + "; ".join(bad))
sys.exit(bool(bad))
