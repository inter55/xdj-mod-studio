"""look_qemu_test.py LOOK [SECONDS] -- a look in the app's own emulator (QEMU:
real boot from the modded firmware image, real track, real time). Boots,
inserts cache/stick7.img, loads + plays, saves screens to build/look_qemu/."""
import os
import sys
import threading
import time
sys.path[:0] = [".", "tools"]
from PIL import Image                                # noqa: E402
from emu import qemu_app                             # noqa: E402

look = sys.argv[1] if len(sys.argv) > 1 else "1500x"
os.makedirs("build/look_qemu", exist_ok=True)
app = qemu_app.QemuApp(headless=True)
app.look, app.view = look, "screen"
S = {l.split()[2].lstrip("_"): int(l.split()[0], 16) for l in open("build/viewengine/ve.syms")}
alive, bad = [True], []


def ticker():
    t = time.time()
    while alive[0]:
        now = time.time()
        try:
            app.tick(now - t)
        except Exception as e:                       # noqa: BLE001
            print("tick:", e)
        t = now
        time.sleep(1 / 60)


def shot(n):
    with app.rfb.lock:
        Image.fromarray(app.rfb.fb[:480, :800].copy()).save(f"build/look_qemu/{look}_{n}.png")


def chk(ok, what):
    print("  ok  " if ok else "  FAIL", what, flush=True)
    if not ok:
        bad.append(what)


def key(k, hold=0.3, after=1.2):
    app.key_event(k, True); time.sleep(hold); app.key_event(k, False); time.sleep(after)


threading.Thread(target=ticker, daemon=True).start()
app._boot("Stock v1.15 + mods", "qemu-mods", None)
t0 = time.time()
while app.info()["state"] != "running" and time.time() - t0 < 90:
    time.sleep(0.5)
chk(app.info()["state"] == "running", f"boots ({time.time() - t0:.0f} s): {app.info()['status']}")
time.sleep(4); shot("home")
app.insert_usb(os.path.abspath("cache/stick7.img")); time.sleep(8)


def rd(a):
    try:
        return app.read32(a)
    except Exception:                                # noqa: BLE001
        return None


def tap(x, y, after=1.5):
    app._touch_px = (x, y); time.sleep(0.2); app._touch_px = None; time.sleep(after)


def push(after=1.5):
    app.st.held.add("RotaryPush"); time.sleep(0.15); app.st.held.discard("RotaryPush"); time.sleep(after)


LEN, MODEW, POS = 0x0BA3C050, 0x0BA371D4, 0x0C0E6D18
sys.path[:0] = ["tools/viewengine"]
import viewstyles as VS                              # noqa: E402
x0, y0, x1, y1 = VS.layout(look).have["browse"]
tap((x0 + x1) // 2, (y0 + y1) // 2, 2.5)
chk(rd(MODEW) == 2, "BROWSE opens from the new button")
for i in range(9):
    push(); shot(f"nav{i}")
    if rd(LEN):
        break
time.sleep(6)
chk(bool(rd(LEN)), f"a track loads (length {rd(LEN)})")
if rd(MODEW) == 2:
    app.st.held.add("Browse"); time.sleep(0.15); app.st.held.discard("Browse"); time.sleep(2)
chk(rd(MODEW) == 1, f"player screen is up ({rd(MODEW)})")
for _ in range(4):
    a = rd(POS); time.sleep(1.5)
    if (rd(POS) or 0) - (a or 0) > 75:
        break
    app.st.held.add("PlayPause"); time.sleep(0.15); app.st.held.discard("PlayPause"); time.sleep(1.5)
d0, p0, t0 = rd(S["ve_draws"]), rd(POS), time.time()
time.sleep(10)
dt = time.time() - t0
d1, p1 = rd(S["ve_draws"]), rd(POS)
chk(d0 is not None and d1 - d0 > 20, f"the new screen draws: {(d1 - d0) / dt:.1f} times a second")
chk(abs((p1 - p0) / 150 / dt - 1) < .1, f"the track plays at {(p1 - p0) / 150 / dt:.2f}x real time meanwhile")
chk(rd(S["ve_bad"]) == 0, "no drawing step refused")
shot("play")
x0, y0, x1, y1 = VS.layout(look).have["perform"]
tap((x0 + x1) // 2, (y0 + y1) // 2, 3)
chk(rd(MODEW) == 7, "PERFORM opens from the new button"); shot("perform")
x0, y0, x1, y1 = VS.layout(look, True).have["perform"]
tap((x0 + x1) // 2, (y0 + y1) // 2, 3)
chk(rd(MODEW) == 1, "and back")
alive[0] = False
app.close()
print("RESULT:", "FAIL " + "; ".join(bad) if bad else "PASS")
sys.exit(bool(bad))
