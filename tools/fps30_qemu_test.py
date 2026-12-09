#!/usr/bin/env python3
"""fps30_qemu_test.py -- QEMU (real firmware at real speed): screen passes per
second of the deck's own clock, stock vs the 30 fps patch (tools/fps30.py
SITES baked into a copy of the image). Idle main screen, then BROWSE open.

    .venv/bin/python tools/fps30_qemu_test.py
"""
import os, sys, time, threading
sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_QEMU_AUDIO", "none")
from emu import qemu_app            # noqa: E402
import fps30                        # noqa: E402

PASSES, SYS_MS = fps30.PASSES, 0x0B704A80
BASE = 0x08000000


def kernel(patched):
    src = qemu_app.kernel_image()
    if not patched:
        return src
    img = bytearray(open(src, "rb").read())
    for a, old, new, _ in fps30.SITES:
        o = a - BASE
        assert int.from_bytes(img[o:o + 2], "little") == old, hex(a)
        img[o:o + 2] = new.to_bytes(2, "little")
    out = os.path.abspath("build/kernel_fps30.bin")
    open(out, "wb").write(img)
    return out


def measure(patched):
    os.environ["XDJ_QEMU_KERNEL"] = kernel(patched)
    app = qemu_app.QemuApp(headless=True); app.view = "screen"
    alive = [True]

    def tick():
        t = time.time()
        while alive[0]:
            now = time.time()
            try:
                app.tick(now - t)
            except Exception:
                pass
            t = now; time.sleep(1 / 60)
    threading.Thread(target=tick, daemon=True).start()
    app._boot("Original", "qemu", None)
    t0 = time.time()
    while (app.rfb is None or app.rfb.seq < 3) and time.time() - t0 < 120:
        time.sleep(1)
    time.sleep(45)
    out = {}
    for label in ("main screen", "browse"):
        if label == "browse":
            app._touch_px = (162, 38); time.sleep(0.25); app._touch_px = None; time.sleep(6)
        p0, m0, w0 = app.read32(PASSES), app.read32(SYS_MS), time.time()
        time.sleep(12)
        p1, m1, w1 = app.read32(PASSES), app.read32(SYS_MS), time.time()
        gs = (m1 - m0) / 1000.0
        out[label] = ((p1 - p0) / gs, gs / (w1 - w0))
    alive[0] = False
    app.close()
    return out


res = {}
for patched in (False, True):
    res[patched] = measure(patched)
    for k, (fps, speed) in res[patched].items():
        print(f"{'30 fps patch' if patched else 'stock      '}  {k:12s} {fps:5.1f} screen passes/s "
              f"(emulator at {speed * 100:.0f} % of real time)", flush=True)
ok = all(res[True][k][0] > 27 and res[False][k][0] < 21 for k in res[True])
print("RESULT:", "PASS" if ok else "CHECK")
