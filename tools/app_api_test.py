#!/usr/bin/env python3
"""app_api_test.py -- Studio's server, no deck and no emulator (~15 s): runs it
with an empty HOME and checks who may use it (other web sites may not), the
remembered choices, profiles, the report file and the install check."""
import http.client
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
bad = []


def chk(ok, t):
    print("  ok  " if ok else "FAIL  ", t, flush=True)
    if not ok:
        bad.append(t)


def main():
    home = tempfile.mkdtemp(prefix="xdjhome")
    os.makedirs(os.path.join(home, "Downloads"))
    stick = os.path.join(home, "MY STICK")
    os.makedirs(os.path.join(stick, "PIONEER"))
    env = dict(os.environ, HOME=home, XDJ_DECK_SOUND="0", XDJ_NO_REVEAL="1")
    p = subprocess.Popen([sys.executable, "-m", "studio.app", "--no-browser", "--port", "0"], cwd=ROOT,
                         env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        line = ""
        while not line.startswith("READY"):
            line = p.stdout.readline()
            if not line:
                sys.exit("FAIL: the server did not start")
        port = int(line.split()[1])

        def req(path, body=None, **hd):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
            h = {k.replace("_", "-"): v for k, v in hd.items()}
            c.request("POST" if body is not None else "GET", path,
                      json.dumps(body) if body is not None else None, h)
            r = c.getresponse()
            b = r.read()
            c.close()
            try:
                return r.status, json.loads(b)
            except ValueError:
                return r.status, b
        me = f"http://127.0.0.1:{port}"
        chk(req("/api/state")[0] == 200 and req("/")[0] == 200, "the app's own page works")
        chk(req("/api/setup", {"start": {}}, Origin=me, Sec_Fetch_Site="same-origin")[0] == 200, "own page may change things")
        for n, h in (("another site", {"Origin": "https://example.com"}), ("a file / sandbox", {"Origin": "null"}),
                     ("another local server", {"Origin": "http://127.0.0.1:1"}), ("a renamed host", {"Host": "evil.example"})):
            chk(req("/api/deck/install", {}, **h)[0] == 403, f"{n} is refused")
        chk(req("/api/state", Sec_Fetch_Site="cross-site")[0] == 403, "another site can't read either")

        chk(req("/api/stick", {"path": stick})[1].get("ok"), "stick set")
        chk(req("/api/setup", {"start": {"brake": "9x"}})[0] == 400, "an unknown setting is refused")
        pick = {"wave": True, "pads": True, "fx": "touchfx", "fx_on": True, "stems": False, "flac": False}
        start = {"theme": "crimson-red", "brake": "4x", "gate": "off"}
        req("/api/setup", {"pick": pick, "start": start})
        st = req("/api/state")[1]
        chk(st["pick"] == pick and st["start"] == {"theme": "crimson-red", "brake": "4x"}, "choices are remembered (defaults left out)")

        sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
        own = next(v for v in req("/api/screenspec")[1]["presets"].values() if isinstance(v, dict))
        if own:
            chk(req("/api/look", {"view": "custom", "screen": own, "day": True})[0] == 200, "own look saved")
        import concurrent.futures as CF              # many at once: nothing lost, nothing fails
        with CF.ThreadPoolExecutor(16) as ex:
            rs = list(ex.map(lambda i: req("/api/setup", {"pick": pick} if i % 3 else {"start": start})[0] if i % 2
                             else req("/api/look", {"view": "custom", "day": True})[0], range(120)))
        st = req("/api/state")[1]
        chk(set(rs) == {200} and st["pick"] == pick and st["look"].get("screen") and st["stick"] == stick, "120 changes at once")
        chk(req("/api/look", {"view": "club", "screen": {"x": 1}})[0] == 400
            and req("/api/state")[1]["look"]["view"] == "custom", "a refused design changes nothing")
        r = req("/api/profile/save", {"name": "Club night"})[1]
        chk(r.get("id") == "club-night", f"profile saved: {r}")
        x = req("/api/profile/export", {"id": "club-night"})[1]
        raw = open(x["path"], encoding="utf-8").read()
        chk(home not in raw and "MY STICK" not in raw, "a profile holds no folders")
        req("/api/setup", {"pick": {"wave": False}, "start": {}})
        req("/api/look", {"view": "club", "day": False})
        u = req("/api/profile/use", {"id": "club-night"})[1]
        st = req("/api/state")[1]
        chk(st["pick"] == pick and st["start"]["brake"] == "4x" and u["left"] == [], "profile brings the choices back")
        chk(not own or (st["look"]["view"] == "custom" and st["look"]["day"] and st["look"].get("screen")), "and the own look")
        d = json.loads(raw)
        d["start"]["theme"] = "gone-theme"
        d["look"] = {"view": "../x"}
        q = os.path.join(home, "x.xdjprofile")
        json.dump(d, open(q, "w"))
        i = req("/api/profile/import", {"path": q})[1]
        chk(i.get("left") == ["theme gone-theme"], f"a theme that isn't here is named: {i}")
        json.dump([1], open(q, "w"))
        chk(req("/api/profile/import", {"path": q})[0] == 400, "a wrong file is refused")
        for pid in ("../studio", "a/b", ""):
            chk(req("/api/profile/delete", {"id": pid})[0] == 400, f"id {pid!r} is refused")
        chk(req("/api/profile/delete", {"id": i["id"]})[1].get("ok"), "delete")
        if own:                                   # Community: a built-in look must not drop the own design
            items = req("/api/community")[1].get("items", [])
            v = next((t for t in items if t["share"]["kind"] == "view" and not t["share"]["view"].get("theme")), None)
            if v:
                req("/api/community/install", {"id": v["id"]})
                chk(req("/api/state")[1]["look"].get("screen"), "a Community look keeps your own design")
            v = next((t for t in items if t["share"]["kind"] == "screen"), None)
            if v:
                req("/api/community/install", {"id": v["id"]})
                chk(any("before" in t["name"] for t in req("/api/profiles")[1]), "a Community design: yours is kept as a profile")
        # own waveform colours, the mods-file note, the stick check, the cue sheet
        chk(req("/api/bands", {"bands": "red"})[0] == 400 and req("/api/bands", {"bands": "ff2020-ffa000-40c0ff"})[0] == 200, "waveform colours")
        a, b = (req(f"/api/lookimg?view=club&screen=main{x}")[1] for x in ("", "&bands=ff2020-ffa000-40c0ff"))
        chk(isinstance(b, bytes) and a != b, "they show in the picture")
        req("/api/look", {"view": "club", "day": False})
        sel = {"mode": "3band", "pads": True, "themes": True, "flac": False}
        chk(req("/api/stick/state", sel)[1]["state"] == "none", "no mods file yet")
        os.makedirs(os.path.join(stick, "XDJMODS"))
        open(os.path.join(stick, "XDJMODS", "PACK.BIN"), "wb").write(b"x" * 99)
        chk(req("/api/stick/state", sel)[1]["state"] == "unknown", "a mods file from an older app")
        old_home, os.environ["HOME"] = os.environ.get("HOME"), home
        try:
            r = subprocess.run([sys.executable, "-c", f"""
import sys; sys.path[:0] = ['.', 'tools']
from studio import app as A, stickcheck as K
s = dict({sel!r}, look=A.look_arg()); _, plain, d = A.pack_args(s)
K.write_note({stick!r}, A.APP_VERSION, plain, d); print(plain)"""], cwd=ROOT, env=env, capture_output=True, text=True)
        finally:
            os.environ["HOME"] = old_home
        chk("club@ff2020" in r.stdout and req("/api/stick/state", sel)[1]["state"] == "same", f"up to date: {r.stdout.strip()[-200:]} {r.stderr[-200:]}")
        chk(home not in open(os.path.join(stick, "XDJMODS", "MODS.json")).read(), "no folders in the note")
        chk(req("/api/stick/state", dict(sel, tfilter=True))[1]["state"] == "choices", "other ticks: out of date")
        req("/api/look", {"view": "custom", "day": False})
        chk(req("/api/stick/state", sel)[1]["state"] == "choices", "other look: out of date")
        c = req("/api/ready", dict(sel, fresh=True))[1]
        chk(c[0]["title"] == "No rekordbox library" and any(x["title"] == "No looks file" for x in c), f"stick check on an empty stick: {[x['title'] for x in c]}")
        chk(req("/api/playlists")[0] == 400 and req("/api/cuesheet", {"id": 5})[0] == 400, "no library: no cue sheet, no crash")
        chk(req("/api/histories")[0] == 400 and req("/api/recap", {"id": 5})[0] == 400, "no library: no gig recap, no crash")
        sh = {"format": "xdj-share", "version": 1, "kind": "setup", "name": "x", "title": "X", "setup": {"mods": {"wave": True}, "start": {"brake": "4x"}}}
        chk(req("/api/community/export", {"share": sh})[1].get("ok") is True, "a mod setup can be shared")
        chk(req("/api/community/export", {"share": dict(sh, setup={"mods": {"wave": True}, "start": {"brake": "/etc"}})})[0] == 400, "a wrong one is refused")
        rp = open(req("/api/report", {})[1]["path"], encoding="utf-8").read()
        chk("XDJ Mod Studio" in rp and "crimson-red" in rp and home not in rp and "MY STICK" not in rp, "report: choices in, folders out")
    finally:
        p.terminate()
        p.wait(10)
    from studio import profiles as PF
    t = PF.scrub(f"{os.path.expanduser('~')}/x C:\\Users\\Jane\\a /Users/jane/b <deck serial>")   # noqa
    chk("ane" not in t and "FAMP" not in t and os.path.basename(os.path.expanduser("~")) not in t, f"scrub: {t}")
    from studio.app import StepSum
    s = StepSum()
    for ln in ("0c  covers", "2/5 waveform overview (rgb)", "    RESULT: PASS", "5t  TRACK FILTER (check)",
               "    WARNING: TRACK FILTER NOT INSTALLED -- in use", "5e  theme switching skipped (not selected)",
               "5x  TOUCH FX engine", "5x  TOUCH FX screen", "5w  new screen look skipped (x)"):
        s.feed(ln)
    out = []
    chk(s.report(out.append) == "Track filter" and s.names("off") == ["Theme switching", "Your screen look"]
        and s.names("ok") == ["Overview waveform", "TOUCH FX (no audio-chip restart)"], f"install check: {out}")
    print("RESULT:", "FAIL " + "; ".join(bad) if bad else "PASS")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
