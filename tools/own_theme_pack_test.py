#!/usr/bin/env python3
"""own_theme_pack_test.py APP -- the packaged app, like the 2.2 tester did it: save a
theme of your own, then write the mods file for the USB stick (2.2 stopped at the
themes). Needs a firmware home on this Mac; uses a copy of APP and an empty HOME."""
import json, os, shutil, subprocess, sys, tempfile, time, urllib.request       # noqa: E401
FW = os.path.expanduser("~/Library/Application Support/XDJ Mod Studio/firmware")
PORT, U = 8797, "http://127.0.0.1:8797"
home = tempfile.mkdtemp(); app = os.path.join(home, "app.app")
subprocess.run(["cp", "-cR", sys.argv[1], app], check=True)
fw = os.path.join(home, "Library", "Application Support", "XDJ Mod Studio", "firmware")
shutil.copytree(FW, fw, ignore=shutil.ignore_patterns("*.bak"))
stick = os.path.join(home, "STICK"); os.makedirs(os.path.join(stick, "PIONEER")); os.makedirs(os.path.join(home, "Downloads"))
srv = os.path.join(app, "Contents", "Resources", "server", "XDJ Mod Studio")
p = subprocess.Popen([srv, "--no-browser", "--port", str(PORT)], cwd=home, stdout=open(os.path.join(home, "srv.log"), "w"), stderr=subprocess.STDOUT,
                     env=dict(os.environ, HOME=home, XDJ_DECK_SOUND="0", XDJ_NO_REVEAL="1"))


def call(path, body=None):
    r = urllib.request.Request(U + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=60).read())


def job(path, body):
    j = call(path, body)["job"]
    while True:
        x = [q for q in call("/api/jobs") if q["id"] == j][0]
        if x["state"] != "running": return x
        time.sleep(3)


ok = False
try:
    for _ in range(60):
        try: call("/api/state"); break
        except OSError: time.sleep(1)
    call("/api/stick", {"path": stick}); call("/api/look", {"view": "3000"}); call("/api/meter", {"stock": True})
    print("theme:", job("/api/theme/save", {"name": "mein-gruen", "spec": dict(hue=100., sat=1.3, val=1., spread=.5)})["state"], flush=True)
    call("/api/start", {"start": {"theme": "mein-gruen"}}) if "--start" in sys.argv else None
    x = job("/api/stick/pack", dict(mode="rgb", pads=True, themes=True, liveks=False, stems=False, phase=True, flac=False, touchfx=False))
    lines = [ln if isinstance(ln, str) else str(ln) for ln in x.get("log") or []]
    print("\n".join(ln for ln in lines if any(k in ln for k in ("left out", "REFUSED", "STOP", "CHECK", "wrote ", "look is on", "LOOKS.BIN"))))
    size = os.path.getsize(os.path.join(stick, "XDJMODS", "PACK.BIN")) if x["state"] == "done" else 0
    print("mods file:", x["state"], size, x.get("error") or "")
    ok = x["state"] == "done" and size > 1e5 and any("left out" in ln for ln in lines)
finally:
    p.terminate(); p.wait(20); shutil.rmtree(home, ignore_errors=True)
print("RESULT:", "PASS" if ok else "FAIL"); sys.exit(not ok)
