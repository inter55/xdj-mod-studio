#!/usr/bin/env python3
"""artguard_test.py MACHINE.pkl -- a big embedded cover must not hurt the mods.

MACHINE = a machine with the mods installed (mock_install.py with
MOCK_OUT_DIR). Inserts a stick with un-exported MP3s carrying 500x500 covers,
highlights them in the folder view, loads one. The emulator's picture chip
(emu/jpu.py) unpacks them where the firmware tells it to.
Then every module must be unchanged and the deck alive, and an 80x80 cover
must still be accepted. NOGUARD=1 = the released 1.4 behaviour (must FAIL).
Needs ffmpeg.
"""
import ctypes, os, subprocess, sys, tempfile
sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_USB_FAST", "1")
from PIL import Image                        # noqa: E402
from emu.machine import Machine              # noqa: E402
from emu import fastcpu, panl                # noqa: E402
from emu.usbdisk import open_disk            # noqa: E402
from emu.usbhost import MassStorage          # noqa: E402
from ghosttap_emu import fb_png              # noqa: E402
import artguard                              # noqa: E402
import insert_after_install_test as I        # noqa: E402

ENTRY, PASSED = 0x08BD52CA, 0x08BD5358
MODS = I.MODS + [("centre/cw", None), ("xflac/vfile", None), ("xflac_flac/vfile", None)]


def stick(root):
    os.makedirs(root + "/Music")
    for n, px in (("big_a", 500), ("big_b", 500), ("small", 80), ("s422", 80)):
        j = f"{root}/../{n}.jpg"
        Image.effect_noise((px, px), 60).convert("RGB").save(j, quality=85, subsampling=1 if n == "s422" else 2)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=440:d=60",
                        "-i", j, "-map", "0", "-map", "1", "-c:a", "libmp3lame", "-b:a", "128k",
                        "-c:v", "copy", "-id3v2_version", "3", "-disposition:v", "attached_pic",
                        "-metadata", f"title={n}", "-metadata", f"album={n}",
                        f"{root}/Music/{n}.mp3"], check=True)
    return root


def main():
    m = Machine.load(sys.argv[1])
    mem, dev, c = m.mem, m.mem.dev, m.cpu
    if dev.dspemu:
        dev.dspemu.ratio = 0.1
    print("cover guard in the machine:", artguard.installed(mem))
    if os.environ.get("NOGUARD"):
        artguard.install(mem, revert=True)
    code = []
    for mod, _ in MODS:
        elf = f"build/{mod}.elf"
        for a, b in (I.text(elf) if os.path.exists(elf) else ()):
            live = bytes(mem.r8(a + i) for i in range(len(b)))
            if sum(x == y for x, y in zip(live, b)) > len(b) * 9 // 10:
                code.append((mod, a, live))
    print("modules in RAM:", ", ".join(x[0] for x in code))
    lib = fastcpu.load_lib()
    lib.core_watch_hits.restype = ctypes.c_uint64
    lib.core_set_watch(2, (ctypes.c_uint32 * 2)(ENTRY, PASSED))
    seen = [0, 0]
    decoded = dev._pics().decodes

    def run(n):
        done = 0
        while done < n:
            c.run(limit=400_000); done += 400_000
            h = [int(lib.core_watch_hits(i)) for i in (0, 1)]
            seen[:] = h

    def key(k, n):
        dev.panel_frame = panl.build_frame(keys=[k]); run(3_000_000)
        dev.panel_frame = panl.build_frame(); run(n)

    ok = len(code) >= 6
    with tempfile.TemporaryDirectory() as t:
        root = stick(os.path.join(t, "s"))
        u = dev._usb()
        if u.stick is not None:                  # take the snapshot's stick out
            u.unplug(); u.stick = dev.usb_disk = None
            run(300_000_000)
        dev.usb_disk = open_disk(root); u.stick = MassStorage(dev.usb_disk)
        run(3_000_000_000)

        def check(what):
            nonlocal ok
            t0 = mem.r32(I.MS); run(100_000_000); dt = mem.r32(I.MS) - t0
            bad = [n for n, a, b in code if bytes(mem.r8(a + i) for i in range(len(b))) != b]
            good = dt > 100 and not bad
            ok &= good
            print(f"{what}: covers asked {seen[0]}, unpacked {decoded}, clock +{dt} ms, "
                  f"modules overwritten {bad or 'none'} -> {'ok' if good else 'FAIL'}", flush=True)
            fb_png(m, f"screenshots/artguard_{what}.png")
        key("DevUSB", 300e6); key("RotaryPush", 200e6); key("RotaryPush", 400e6)
        check("big_a")
        for what in ("big_b", "s422", "small"):
            mem.w16(panl.ROTARY_COUNTER, (mem.r16(panl.ROTARY_COUNTER) + 1) & 0xFFFF)
            run(500e6); check(what)
        key("RotaryPush", 600e6); check("loaded")
    asked = seen[0] >= 4
    good80 = (80, 80, 2) in decoded
    print("decoder was asked for every cover:", asked, "| 80x80 still unpacked:", good80)
    ok &= asked and good80
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
