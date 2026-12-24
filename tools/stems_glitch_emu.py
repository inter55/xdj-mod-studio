#!/usr/bin/env python3
"""stems_glitch_emu.py SM_DIR SCENARIO -- EMULATOR ONLY, real audio chip: taps on the
STEMS pads, then EVERY piece of the output (3 ms) is compared with the file: which mix
is it? Shows the delay, the old mix coming back (the glitch) and hard cuts (clicks).

  SCENARIO: one    drums off
            off_on drums off, on again after 2.5 s
            quick  drums off, vocals off 0.25 s later, drums on 0.25 s later
            two    drums off, bass off after 1.5 s (two stems muted)
            base   only make this module's start state (build/glitch_base_*.pkl); ready = the common one"""
import glob, os, struct, sys
sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
os.environ.setdefault("XDJ_PLAY", "1")          # the emulator's fast mode: seconds, not minutes
os.environ["SM_DIR"] = sys.argv[1]
import numpy as np                       # noqa: E402
from emu.machine import Machine          # noqa: E402
import perform_pads as PP                # noqa: E402
import stems_shortahead_emu as SA        # noqa: E402
from dsp_pitch_probe import SH_STEPS_PER_S   # noqa: E402
SC = {"base": [], "ready": [], "one": [(0, 1)], "off_on": [(0, 1), (2.5, 1)], "quick": [(0, 1), (.25, 0), (.5, 1)], "two": [(0, 1), (1.5, 2)]}[sys.argv[2]]
READY = "cache/stems_loud_ready.pkl"      # all mods, test stick in, the cursor on the track, nothing loaded
STICK = "cache/stems_loud_stick"          # cache/stems_test_stick with its STEMS file 2.2x louder (clips) + realigned


def ready():
    """once: user_stick_mounted + the app's mods + our stick, browsed to the file"""
    import stems_flush_emu as SF
    from emu import panl, ui
    from emu.usbdisk import open_disk
    from emu.usbhost import MassStorage
    k = SF.Deck("cache/user_stick_mounted.pkl")
    app = ui.EmuApp.__new__(ui.EmuApp); app.machine, app.fw_name, app.status = k.m, "Stock v1.15", ""; app.apply_wave("rgb")
    u = k.dev._usb(); u.unplug(); k.run(20e6)
    disk = open_disk(STICK); k.dev.usb_disk = disk; u.stick = MassStorage(disk)
    for _ in range(8): k.run(250e6)
    k.key("DevUSB", 150e6); k.key("RotaryPush")
    for _ in range(int(os.environ.get("ART_ROW", "28"))):
        k.mem.w16(panl.ROTARY_COUNTER, (k.mem.r16(panl.ROTARY_COUNTER) + 1) & 0xFFFF); k.run(25e6)
    k.key("RotaryPush")
    from ghosttap_emu import fb_png
    fb_png(k.m, "screenshots/stems_ready.png"); k.m.save(READY)


if sys.argv[2:] == ["ready"]: ready(); sys.exit(0)
base = f"build/glitch_base_{os.path.basename(sys.argv[1].rstrip('/'))}.pkl"
new = not os.path.exists(base) or os.path.getmtime(base) < max(os.path.getmtime(READY), os.path.getmtime(sys.argv[1] + "/sm.bin"))
m = Machine.load(READY if new else base); mem, d = m.mem, m.mem.dev.dspemu
s = SA.swap(m) if new else SA.syms(); g = lambda k: mem.r32(s[k]) if k in s else -1      # noqa: E731


words = []; O = d.asp1.out


def grab():                              # (the list is cut when it gets long: always empty it ourselves)
    n = len(O) // 2 * 2; w = O[:n]; del O[:n]; words.extend(w)


def run(t):
    """t seconds of AUDIO (fast mode: steps are not time); stops when nothing plays"""
    n = len(words) + int(t * 88200)
    for _ in range(int(t * 500) + 1):
        grab()
        if len(words) >= n: break
        m.cpu.run(limit=int(SH_STEPS_PER_S * .004))


if new:                                  # load it with this module in place: it plays by itself
    from emu import panl
    mem.w8(PP.PMASK, 0)
    mem.dev.panel_frame = panl.build_frame(keys=["RotaryPush"]); m.cpu.run(limit=5_000_000); mem.dev.panel_frame = panl.build_frame()
    for i in range(50):
        run(.5)
        if i % 6 == 5: print(i / 2 + .5, "s: buffer", d.bus.read(SA.LEVEL, 4), "reads", g("sm_calls"), "valid", g("sm_valid"), "state", d.bus.read(0x11837BF8, 4), flush=True)
        if i > 14 and g("sm_valid") == 1 and 200 < d.bus.read(SA.LEVEL, 4) < 350 and d.bus.read(0x11837BF8, 4) == 2: break
    m.save(base)
    print(f"playing after {i / 2 + .5} s: chip buffer {d.bus.read(SA.LEVEL, 4)}, reads {g('sm_calls')}", flush=True)
assert g("sm_valid") == 1, "the module has not taken the file over"
if len(sys.argv) < 3 or sys.argv[2] == "base": sys.exit(0)
if os.environ.get("INEXACT"):            # as if the file were an old, un-repaired one: always summed
    nm = os.path.join(os.path.abspath("work/sh-tools/bin"), "sh-elf-nm")
    import subprocess
    mem.w32(next(int(x.split()[0], 16) for x in subprocess.check_output([nm, sys.argv[1] + "/sm.elf"], text=True).splitlines() if x.endswith(" _exact")), 0)
mask0 = mem.r8(PP.PMASK) & 15
grab(); words.clear(); run(.6)      # before the first tap: to line the sound up with the file


t, tap, w0 = 0.0, [], len(words); END = SC[-1][0] + 3.5; q = list(SC); lo = 9999
while t < END:
    while q and t >= q[0][0] - 1e-6:
        mem.w8(PP.PMASK, mem.r8(PP.PMASK) ^ (1 << q.pop(0)[1])); grab(); tap.append((len(words) // 2, mem.r8(PP.PMASK) & 15))
    run(.02); t = (len(words) - w0) / 88200; grab(); lo = min(lo, d.bus.read(SA.LEVEL, 4))
w = (np.array(words, dtype=np.uint32) >> 16).astype(np.uint16).view(np.int16).astype(np.int32)
out = w[:len(w) // 2 * 2].reshape(-1, 2)
# ---- the file's planes around the play position
f = next(p for p in glob.glob(mem.dev.usb_disk.root + "/**/*", recursive=True)
         if p.lower().endswith((".aif", ".aiff", ".wav")) and open(p, "rb").read and os.path.getsize(p) > 1e7
         and (lambda h: (h.seek(-128, 2), h.read(4))[1])(open(p, "rb")) == b"XST4")
fh = open(f, "rb"); fh.seek(-128, 2); tr = fh.read(128); doff, dlen = struct.unpack("<II", tr[4:12]); rel = struct.unpack("<4I", tr[16:32])
dt = ">i2" if tr[12] else "<i2"
p0 = max(0, d.bus.read(SA.PLAYC, 4) - int(END * 75) - 400); N = int((END + 10) * 44100)


def plane(o):
    fh.seek(doff + o + p0 * 2352); return np.frombuffer(fh.read(N * 4), dt).astype(np.int32).reshape(-1, 2)


P = [plane(r) for r in rel]; F = plane(0)
clip = lambda x: np.clip(x, -32768, 32767)                         # noqa: E731
MIX = {k: F if not k else clip(sum((P[i] for i in range(4) if not k >> i & 1), np.zeros_like(F))) for k in range(16)}
k0 = 12000; ref = out[k0:k0 + 8192, 0].astype(float); np.save("build/glitch_out.npy", out)
a = MIX[mask0][:, 0].astype(float); n = 1 << int(np.ceil(np.log2(len(a) + 8192)))
c = np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(ref, n)), n)[:len(a) - 8192]
e2 = np.cumsum(np.r_[0, a ** 2]); nc = c / np.sqrt((e2[8192:8192 + len(c)] - e2[:len(c)] + 1) * (ref ** 2).sum())
j = int(np.argmax(nc)); off = j - k0; err = np.abs(a[j:j + 8192] - ref).mean()
print(f"lined up: match {nc[j]:.4f}, mean error {err:.2f}, file exact flag {tr[36] & 1}, clipped samples in the mix {float((np.abs(F) >= 32767).mean()):.1%}")
assert nc[j] > .99, "the sound is not this file"
W = 128; runs = []; cuts = 0; cur, before = mask0, {mask0}; want = [mask0] + [x[1] for x in tap]; bad = []
for i in range(max(0, -off), min(len(out), len(F) - off) - W, W):
    fit = {k for k in set(want) if np.abs(out[i:i + W] - MIX[k][i + off:i + off + W]).mean() < 3}
    now = [x[1] for x in tap if x[0] <= i][-1:] or [mask0]          # where a stem is silent several mixes fit: the wanted one counts
    k = -1 if not fit else now[0] if now[0] in fit and (cur not in fit or now[0] in before) else cur if cur in fit else min(fit)
    if k >= 0 and k != cur and runs and runs[-1][1] >= 0 and k not in before: cuts += 1    # from one mix into another with nothing between
    before = fit
    if k >= 0: cur = k
    if runs and runs[-1][1] == k: runs[-1][2] = i + W
    else: runs.append([i, k, i + W])
for a, k, b in runs[:40]: print(f"  {a / 44100:6.3f} .. {b / 44100:6.3f} s  {'mixed (fade / cut)' if k < 0 else format(k, '04b')}")
delay = []
for n, (at, mk) in enumerate(tap):
    nxt = tap[n + 1][0] if n + 1 < len(tap) else len(out); hit = next((a for a, k, b in runs if k == mk and b > at and b - max(a, at) > 1000), None)
    delay.append(None if hit is None else max(0, hit - at) / 44100)
final = next((a for a, k, b in runs if k == want[-1] and b > tap[-1][0]), len(out))
back = [r for r in runs if r[0] > final and r[1] != want[-1]]
if back: bad.append(f"the old mix came back {len(back)} times")
order = [k for a, k, b in runs if k >= 0 and b - a > 256]; order = [k for i, k in enumerate(order) if not i or order[i - 1] != k]
it = iter(want); sub = all(any(k == x for x in it) for k in order)
if not sub: bad.append(f"mixes heard out of order {[format(k, '04b') for k in order]}")
lng = max((b - a for a, k, b in runs if k < 0), default=0)
if cuts: bad.append(f"{cuts} hard cuts")
if delay[-1] is None: bad.append("last tap never heard")
print(f"delays {['-' if x is None else f'{x:.2f}' for x in delay]} s, longest mixed stretch {lng / 44.1:.0f} ms, lowest chip buffer {lo}, overtaken {g('sm_drbump')}, written {g('sm_drblk')}, "
      f"fades {g('sm_drfade')}, failed {g('sm_drwfail')}, late {g('sm_drlate')}, slow blocks {g('sm_drsubf')}, chunks {g('sm_cn')}, chip error {d.error}")
print(f"RESULT {sys.argv[1]} {sys.argv[2]}:", "PASS" if not bad else f"FAIL {bad}"); sys.exit(bool(bad))
