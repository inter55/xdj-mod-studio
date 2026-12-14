#!/usr/bin/env python3
"""viewengine_custom_test.py [N] -- the custom screen builder: N random designs
(default 60) must compile and fit the deck's memory; the presets (simple and
free), an empty screen, an empty screen with the missing buttons added and a
few random ones then RUN on the emulated deck: the deck clock runs, the screen
draws, the engine's code stays whole, PERFORM opens from wherever the design
put it (or from its usual place when it is not on the design) and closes."""
import os, random, sys, time
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine              # noqa: E402
from emu import panl                         # noqa: E402
from ghosttap_emu import fb_png              # noqa: E402
import emuinst, repro_freeze as RF, viewstyles as VS, screen_spec as S    # noqa: E402

ROOM, ROOM7 = 0x20000, 0x60000
rnd = random.Random(int(os.environ.get("SEED", 1)))
ok, bad = True, []


def chk(c, what):
    global ok
    ok &= bool(c)
    if not c:
        bad.append(what); print("FAIL", what, flush=True)


def hexcol(): return "#%06x" % rnd.randrange(1 << 24)


def rand_free():
    """what a user can make in Advanced: any pieces, anywhere, any size"""
    m = S.meta() if hasattr(S, "meta") else None
    items = []
    for t in rnd.sample(list(S.WIDGETS), rnd.randint(2, len(S.WIDGETS))) + rnd.choices(list(S.WIDGETS), k=rnd.randint(0, 12)):
        _l, _d, mw, mh, dw, dh, opts = S.WIDGETS[t]
        if t in S.ONCE and any(i["type"] == t for i in items):
            continue
        w, h = rnd.randint(mw, max(mw, min(800, dw * 2))), rnd.randint(mh, max(mh, min(480, dh * 2)))
        it = {"type": t, "x": rnd.randint(0, 800 - min(w, 800)), "y": rnd.randint(0, 480 - min(h, 480)), "w": w, "h": h}
        for n, (o, d) in opts.items():
            k = o.split()
            it[n] = (rnd.random() < .5 if k[0] == "bool" else rnd.choice(S.ROLES) if k[0] == "color" else
                     rnd.choice(k[1:]) if k[0] == "choice" else "My deck 123 ÄÖ" if k[0] == "text" else
                     type(d)(rnd.uniform(float(k[1]), float(k[2]))))
        if t == "button":
            it["which"] = rnd.choice([k for k in S.CONTROLS if k != "needle"])
        items.append(it)
    c = {k: hexcol() for k in S.PRESETS["studio"]["colors"]}
    return {"name": "rnd", "font": rnd.choice(list(S.FONTS)), "radius": rnd.randint(0, 16),
            "caps": rnd.random() < .5, "colors": c, "items": items[:S.MAX_ITEMS]}


def rand_stack():
    b = {k: (dict(v) if isinstance(v, dict) else v) for k, v in S.PRESETS[rnd.choice(list(S.PRESETS))].items()}
    b["blocks"] = rnd.sample(b["blocks"], rnd.randint(1, len(b["blocks"])))
    if not any(x["type"] == "waveform" for x in b["blocks"]):
        b["blocks"].append({"type": "waveform", "playhead": .5, "zoom": 3, "style": "bands", "played": .4})
    b["font"] = rnd.choice(list(S.FONTS)); b["radius"] = rnd.randint(0, 16)
    b["colors"] = {k: hexcol() for k in b["colors"]}
    return b


n = int(sys.argv[1]) if len(sys.argv) > 1 else 60
good, refused, big, big7, over = [], 0, 0, 0, 0
t0 = time.time()
for i in range(n):
    d = rand_free() if i % 3 else rand_stack()
    try:
        d = S.check(d) if hasattr(S, "check") else d
        a, b = VS.compile_view(d)[0], VS.compile_view(d, True)[0]
    except S.SpecError as e:                 # a clear message for the user is fine
        refused += 1; print("refused:", e); continue
    except Exception as e:                   # noqa: BLE001
        import json
        chk(False, f"design {i}: {type(e).__name__}: {e}"); open(f"build/custom_bad_{i}.json", "w").write(json.dumps(d)); continue
    big, big7 = max(big, len(a)), max(big7, len(b))
    if len(a) > ROOM:                        # the app says so (api/screencheck) and the installer refuses
        over += 1; continue
    chk(len(b) <= ROOM7, f"design {i}: PERFORM {len(b)} bytes do not fit")
    good.append(d)
print(f"{n} random designs: {len(good)} compile, {refused} refused with a message, {over} too big; biggest {big} of {ROOM}, PERFORM {big7} of {ROOM7} ({time.time() - t0:.0f} s)", flush=True)

runs = {k: v for k, v in S.PRESETS.items()}
runs.update({k + " (free)": S.to_items(v) for k, v in S.PRESETS.items()})
runs["empty"] = S.BLANK; runs["empty + missing"] = S.add_missing(S.BLANK)
for i, d in enumerate(good[:int(os.environ.get("RUNS", 5))]):
    runs[f"random {i}"] = d
if os.environ.get("ONLY"):
    runs = {k: v for k, v in runs.items() if os.environ["ONLY"] in k}
for name, d in runs.items():
    m = Machine.load("cache/user_icbto_playing.pkl"); mem = m.mem
    RF.install(m, {"core", "pads", "hc", "stems", "touchfx"})
    run = lambda k: m.cpu.run(limit=int(k))      # noqa: E731
    s = emuinst.install(mem, d)
    code = open("build/viewengine/ve.bin", "rb").read()
    t, dr = mem.r32(0x0B704A80), mem.r32(s["ve_draws"])
    run(150e6)
    chk(mem.r32(0x0B704A80) - t > 300 and mem.r32(s["ve_draws"]) - dr > 3, f"{name}: runs ({mem.r32(0x0B704A80) - t} ms, {mem.r32(s['ve_draws']) - dr} draws)")
    fb_png(m, "screenshots/viewengine/custom_" + name.replace(" ", "_").replace("(", "").replace(")", "").replace("+_", "") + ".png")
    r = S.controls_of(d).get("perform")
    if not r:
        x, y, w, h = S.CONTROLS["perform"][1]; r = (x, y, x + w, y + h)
    for want in (7, 1):
        mem.dev.panel_frame = panl.build_frame(touch=((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)); run(14e6)
        mem.dev.panel_frame = panl.build_frame(); run(110e6)
        chk(mem.r32(0x0BA371D4) == want, f"{name}: PERFORM {'opens' if want == 7 else 'closes'} (screen {mem.r32(0x0BA371D4)})")
        if want == 7:                        # every design's PERFORM closes with the same button spot
            p = VS.layout(d, True).have.get("perform", r); r = p
    base = s["ve_head"]
    chk(all(mem.r8(base + i) == code[i] for i in range(0x100, 0x3000)), f"{name}: engine code whole")
    print(f"{name}: done", flush=True)
print("RESULT:", "PASS" if ok else "FAIL", bad)
