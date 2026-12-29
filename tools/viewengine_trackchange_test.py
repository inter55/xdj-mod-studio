#!/usr/bin/env python3
"""viewengine_trackchange_test.py [VE_DIR] -- skip from "Adventure" to its list
neighbour "Adventure (DJ DLG & Redroche Remix)" (deck, 2026-12-27):
  1. the title must end up the remix's: after a load the deck reads the
     neighbour's tags into the loaded track's record;
  2. no old waveform in between: the deck's own picture under ours holds the
     colours of some earlier moment and showed when the track unloaded.
Case 2 is a race with the display, so several moments are tried, 6 at a time.
Snapshot cache/trackchange_list.pkl (cursor on Adventure) + cache/trackchange_stick (APFS clone of
the library with 3-band data): `prep` makes both (~1 min)."""
import os, subprocess, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ["XDJ_DECK_SOUND"] = "0"
SNAP, STICK, LIB = "cache/trackchange_list.pkl", "cache/trackchange_stick", os.path.expanduser("~/Downloads/Rekordbox stuff")
PHASES = (0, 1, 3, 5, 7, 9)


def prep():
    from emu.machine import Machine
    from emu.usbdisk import FolderDisk
    from emu import panl
    import repro_freeze as RF, trackfilter as TF
    if not os.path.isdir(STICK):
        os.mkdir(STICK); subprocess.run(["cp", "-cR", LIB + "/.", STICK], check=True)
        subprocess.run([sys.executable, "tools/make_3band.py", STICK], check=True, stdout=subprocess.DEVNULL)
    m = Machine.load("build/review_1110/tl_before.pkl"); mem = m.mem; u = mem.dev.usb
    u.unplug(); u.stick.disk = FolderDisk(os.path.abspath(STICK)); m.cpu.run(limit=1_800_000_000)
    def key(k, n):
        for keys, t in (([k], 12e6), ([], n)):
            mem.dev.panel_frame = panl.build_frame(keys=keys); m.cpu.run(limit=int(t))
    def turn(n):
        for _ in range(n):
            mem.w16(panl.ROTARY_COUNTER, (mem.r16(panl.ROTARY_COUNTER) + 1) & 0xFFFF); m.cpu.run(limit=8_000_000)
        m.cpu.run(limit=20_000_000)
    RF.install(m, {"core", "pads", "hc", "touchfx", "titlekey", "themes"})
    key("DevUSB", 300e6); turn(2); key("RotaryPush", 200e6)
    ids = TF.rows(mem)[0]
    assert len(ids) == 263 and ids[:2] == [131, 120], ids[:3]
    m.save(SNAP); print("saved", SNAP)


def one(d, phase, mode):
    import tempfile
    import numpy as np
    from PIL import Image
    from emu.machine import Machine
    from emu import panl
    from ghosttap_emu import fb_png
    import emuinst, rgb_overview as RO
    m = Machine.load(SNAP); mem = m.mem
    f = os.path.join(tempfile.gettempdir(), f"trackchange_{os.getpid()}.png")
    def run(n, k=()): mem.dev.panel_frame = panl.build_frame(keys=list(k)); m.cpu.run(limit=int(n))
    def pic(): fb_png(m, f); return np.asarray(Image.open(f).convert("RGB")).astype(int)
    # the deck's own waveform is last drawn during the load, in 3-band; then blue / RGB is picked
    emuinst.install(mem, "3000", d=d); mem.w8(RO.MODE_ADDR, 2)
    run(100e6); run(12e6, ["RotaryPush"]); run(400e6)
    assert mem.r32(0x09D246D0) == 131 and mem.r32(0x0BA3C050) > 40000, "Adventure is not loaded"
    mem.w8(RO.MODE_ADDR, mode); run(200e6 + phase * 2.6e6); t0 = pic()[3:28, 108:400]; bad = 0
    for i in range(24):
        run(2e6, ["TrackFwd"] if i < 6 else ())
        # the deck's own playhead (middle of the screen, ours is at x 218) with a waveform beside it
        p = pic()[150:260]; c = p[:, 410:]
        bad += bool((p[:, 396:402].min(2) > 200).all(0).any()) and int((c.max(2) - c.min(2) > 60).sum()) > 5
    run(250e6); p = pic(); os.remove(f)
    assert mem.r32(0x09D246D0) == 120, "the remix did not load"
    w = lambda q: int(np.where((q.sum(2) > 500).any(0))[0].max(initial=0))      # noqa: E731  how far right the name goes
    a, b = w(t0), w(p[3:28, 108:400])
    print(f"  phase {phase} mode {mode}: old picture seen {bad}x, title width {a} -> {b}")
    return not bad and b > a + 100


if __name__ == "__main__":
    if sys.argv[1:] == ["prep"]:
        prep(); sys.exit(0)
    d = sys.argv[1] if len(sys.argv) > 1 else "build/viewengine"
    if len(sys.argv) > 3:
        sys.exit(not one(d, int(sys.argv[2]), int(sys.argv[3])))
    if not os.path.exists(SNAP):
        print("SKIP: no", SNAP, "(run with `prep`)"); sys.exit(0)
    jobs = [subprocess.Popen([sys.executable, __file__, d, str(p), str(i & 1)]) for i, p in enumerate(PHASES)]
    ok = not any([j.wait() for j in jobs])
    print("RESULT:", "PASS" if ok else "FAIL"); sys.exit(not ok)
