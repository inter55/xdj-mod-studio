#!/usr/bin/env python3
"""monkey_test.py PACK.BIN [SEED] [SECONDS] -- hammer a playing deck that has
exactly what the mods file PACK.BIN puts on it with random buttons, touches,
swipes, holds, knob turns, tempo and jog moves (and now and then the stick out
and in). A crash the ordinary tests don't look for shows as: screen or clock
stopped, a CPU exception, the audio chip in error, or a mod's code changed.
Prints the last actions then; the same SEED repeats the same run.
PACK.BIN = "-": the modules as built now instead, Classic or LOOK=name.
STOCK=1 = the same presses without mods (is it ours or the deck's?)."""
import collections, os, random, subprocess, sys, time
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine              # noqa: E402
from emu import panl                         # noqa: E402
from ghosttap_emu import fb_png              # noqa: E402
import frametime as F, stick_pack as SP      # noqa: E402

pack = open(sys.argv[1], "rb").read() if sys.argv[1] != "-" else None
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
secs = float(sys.argv[3]) if len(sys.argv) > 3 else 50
rnd, stock = random.Random(seed), bool(os.environ.get("STOCK"))
m = Machine.load(os.environ.get("CKPT", "cache/user_icbto_playing.pkl")); mem = m.mem
if pack and not stock: SP.apply_model(mem.r8, mem.w8, pack)
elif not stock:
    import repro_freeze as RF
    RF.install(m, {"core", "pads", "hc", "stems", "touchfx", "titlekey", "pm", "flac", "themes", "doubles", "listinfo"})
    if os.environ.get("LOOK"):
        import emuinst                       # noqa: E402
        emuinst.install(mem, os.environ["LOOK"])
for i, v in enumerate(F.CODE): mem.w8(F.CAVE + i, v)
mem.w32(F.POOL, F.CAVE)
tempo, last, n = 250, collections.deque(maxlen=12), collections.Counter()


def frame(steps, **k):
    mem.dev.panel_frame = panl.build_frame(tempo=tempo, **k); m.cpu.run(limit=int(steps))


PICKED = {int(x.split()[0], 16) + i for x in open("build/touchfx/tfx.syms") if x.split()[-1] in ("_bu_sel", "_bu_len") for i in range(4)}      # BUILD UP choices live beside its code


def code_bytes():
    """every mod's .text as it is now, by module"""
    out = {}
    for d in ("viewengine/ve", "touchfx/tfx", "hotcue8/hc", "phasemeter/pm", "trackfilter/tf", "utility/ut", "listinfo/li",
              "doubles/db", "bjqueue/bj", "titlekey/tk", "stems/sm", "centre/cw", "lighttext/lt", "themesw/ts"):
        t = subprocess.run(["work/sh-tools/bin/sh-elf-objdump", "-h", f"build/{d}.elf"], capture_output=True, text=True).stdout
        for ln in t.splitlines():
            w = ln.split()
            if len(w) > 3 and w[1] in (".text", ".c2"):
                a, z = int(w[3], 16), int(w[2], 16)
                out[d + w[1]] = bytes(0 if a + i in PICKED else mem.r8(a + i) for i in range(z))
    return out


frame(300e6); base = code_bytes(); exc0 = m.exc_total
KEYS = [k for k in panl.BUTTONS if k not in ("NeedlePositionFwd", "JogRoundFwd", "JogPositionFwd", "RecMode", "Delete", "Memory", "DevLink", "DevRekordbox")]
SHORT, LONG = 14e6, 260e6


# FOCUS=1: mostly the 2.3 screens (Classic places; under a look its own row of tabs too), the stick stays in
HOT = ([(62, y) for y in (224, 239, 254, 269, 284, 299)] * 3 + [(156 + 84 * i, 262) for i in range(6)] + [(676, 103), (748, 103), (676, 137), (748, 137)]
       + [(712, 230)] * 6 + [(503, 90)] * 3 + [(593, 90)] * 4 + [(658, 90), (730, 90), (730, 90), (730, 22), (730, 22)] + [(705, 37)] * 5
       + [(60 + 113 * i, 238) for i in range(7)] * 2 + [(730, 290)] * 4 + [(500, 290), (545, 290), (590, 290), (637, 290)])


def act():
    global tempo
    r = rnd.random()
    if os.environ.get("FOCUS") and r < .75:
        if rnd.random() < .15: frame(SHORT, keys=[rnd.choice(["Browse", "RotaryPush", "RotaryPush", "PlayPause", "Cue"])]); return "key (focus)"
        x, y = rnd.choice(HOT); x += rnd.randrange(-6, 7); y += rnd.randrange(-4, 5)
        frame(rnd.choice((6e6, 14e6, 14e6, 40e6)), touch=(x, y)); return f"touch {x},{y} (focus)"
    if os.environ.get("FOCUS") and r > .97: return "wait"
    if r < .30:
        k = rnd.choice(KEYS + ["Browse", "RotaryPush", "Back", "MenuUtility"]); h = LONG if rnd.random() < .12 else SHORT
        frame(h, keys=[k]); return f"key {k}{' long' if h == LONG else ''}"
    if r < .70:
        x, y = rnd.randrange(4, 796), rnd.randrange(4, 476)
        if rnd.random() < .5: x, y = rnd.randrange(16, 616), rnd.randrange(150, 310)          # where PERFORM's pads are
        h = LONG if rnd.random() < .1 else rnd.choice((6e6, 14e6, 30e6))
        frame(h, touch=(x, y)); return f"touch {x},{y} {h / 1e6:.0f}M"
    if r < .80:
        x, y, dx, dy = rnd.randrange(60, 740), rnd.randrange(60, 440), rnd.randrange(-60, 60), rnd.randrange(-25, 25)
        for i in range(6): frame(4e6, touch=(min(795, max(4, x + i * dx)), min(475, max(4, y + i * dy))))
        return f"swipe {x},{y} by {6 * dx},{6 * dy}"
    if r < .90:
        d = rnd.choice((1, -1)) * rnd.randrange(1, 12)
        for _ in range(abs(d)): mem.w16(0x0B6C7B48, (mem.r16(0x0B6C7B48) + (1 if d > 0 else -1)) & 0xFFFF); frame(2e6)
        return f"knob {d}"
    if r < .93: frame(20e6, touch=(680, 40)); return "PERFORM"
    if r < .97: tempo = rnd.randrange(0, 499); return f"tempo {tempo}"
    if mem.dev.usb is not None and mem.dev.usb.stick is not None:
        mem.dev.usb.unplug(); frame(rnd.choice((40e6, 400e6))); return "stick out (and in)"
    return "wait"


t0, why, shown = time.time(), None, 0
while time.time() - t0 < secs and not why:
    k = act(); n["actions"] += 1; last.append(k)
    frame(rnd.choice((8e6, 25e6, 60e6)))
    if os.environ.get("SHOTS") and n["actions"] % 4 == 0: os.makedirs("screenshots", exist_ok=True); fb_png(m, f"screenshots/mk{seed}_{n['actions']:03d}.png")
    if n["actions"] % 6: continue
    c, p = mem.r32(F.SYS_MS), mem.r32(F.DATA); frame(80e6)
    if mem.r32(F.SYS_MS) - c < 50: why = "the deck's clock stopped"
    elif mem.r32(F.DATA) == p:
        frame(900e6)                                   # (a load may hold the screen for a moment)
        if mem.r32(F.DATA) == p: why = "the screen stopped"
    if m.exc_total != exc0: why = f"CPU exception {[(hex(a), hex(b), hex(c)) for a, b, c in list(m.excs)[-3:]]}"
    d = getattr(mem.dev, "dspemu", None)
    if d is not None and getattr(d, "err", None): why = f"audio chip: {d.err}"
now = code_bytes()
hit = [f"{k}+{next(i for i in range(len(v)) if v[i] != now[k][i]):#x}" for k, v in base.items() if v != now[k]]
if hit and not stock: why = (why or "") + f" code changed: {hit}"
os.makedirs("screenshots", exist_ok=True); fb_png(m, f"screenshots/monkey_{seed}.png")
print(f"seed {seed}: {n['actions']} actions, screen {mem.r32(0x0BA371D4)}, pictures {mem.r32(F.DATA)}")
if why: print("  after:", " | ".join(last))
print("RESULT:", f"FAIL {why}" if why else "PASS")
sys.exit(bool(why))
