#!/usr/bin/env python3
"""bundle.py -- build the website patcher's files (site/patcher/).

    .venv/bin/python tools/webpatch/bundle.py [--hashes] [--boot] [--only KEY,..]

1. build/webpatch/bundle/ = the slice of this repo the in-browser build
   needs (the builder + the mod modules it runs, emu/fwhome + paths, our
   compiled deck modules), plus webdata/: pre-rendered PERFORM glyph tables
   (rendered WITHOUT the firmware home, so no firmware pixels) and our own
   synthesized pad artwork. Zipped to site/patcher/bundle.zip.
2. --hashes: builds every preset x waveform mode from the official v1.15
   file IN THAT BUNDLE (same code + data as the browser), records each
   firmware-image fingerprint in site/patcher/presets.json; --boot also
   boot-tests each in the emulator (permanent_build --emu) and only lists
   the ones that PASS. The page refuses anything not on the list.
Nothing firmware-derived goes into site/: the user's file stays in their
browser.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "build", "webpatch", "bundle")
SITE = os.path.join(ROOT, "site", "patcher")
STOCK = os.path.join(ROOT, "FIRMWARE", "XDJ700_stock_v1.15.UPD")
PY = ["tools/permanent_build.py", "tools/bjqueue_apply.py", "tools/artguard.py", "tools/fwtool.py", "tools/lzss_boot.py", "tools/shbuild.py",
      "tools/aafont.py", "tools/perform_pads.py", "tools/shasm.py", "tools/mysettings.py",
      "tools/rgb_detail.py", "tools/rgb_overview.py", "tools/theme_fixed.py",
      "tools/theme_rev.py", "tools/theme_switch.py", "tools/utility.py",
      "tools/vredirect.py", "tools/webpatch/webpatch.py",
      "emu/__init__.py", "emu/fwhome.py", "emu/paths.py"]
BINS = ["bjqueue/bj", "centre/cw", "fx/fx", "fx/ksh", "hotcue8/hc", "hcpad/hp", "keyshift/ks", "keyshift/ksh",
        "phasemeter/pm", "stems/sm", "touchfx/tfx", "usbloader/ld", "utility/ut"]
# files no browser build may contain (firmware or firmware-derived)
FORBID = (".UPD", ".img", ".pkl", "pad_digits", "screens.npz", "blk1")


def make_bundle():
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    for f in PY:
        d = os.path.join(OUT, f)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, f), d)
    for b in BINS:
        for ext in (".bin", ".syms"):
            d = os.path.join(OUT, "build", b + ext)
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copy2(os.path.join(ROOT, "build", b + ext), d)
    wd = os.path.join(OUT, "webdata")
    os.makedirs(wd)
    # glyph tables + pad art, rendered with an EMPTY firmware home: no
    # firmware pixels can reach them (aafont falls back to the system face)
    empty = tempfile.mkdtemp()
    code = ("import sys,os,numpy as np; sys.path[:0]=['tools','.']; import aafont\n"
            "from emu import fwhome\n"
            f"wd={wd!r}\n"
            "assert aafont._stock_digits() is None, 'firmware digits leaked in'\n"
            "for k in ('pad','tab','key','small'):\n"
            "    open(os.path.join(wd,'font_'+k+'.bin'),'wb').write(aafont.blob(k))\n"
            "np.save(os.path.join(wd,'pad_edges.npy'), fwhome.synth_pad_edges())\n")
    env = dict(os.environ, XDJ_FW_DIR=empty, XDJ_ROOT=empty)   # no repo-copy fallback either
    env.pop("XDJ_WEB_DATA", None)
    subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, check=True)
    for dp, _, fs in os.walk(OUT):
        for f in fs:
            assert not any(x in f for x in FORBID), f"forbidden file in bundle: {f}"
    os.makedirs(SITE, exist_ok=True)
    z = os.path.join(SITE, "bundle.zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for dp, _, fs in os.walk(OUT):
            for f in sorted(fs):
                p = os.path.join(dp, f)
                zf.write(p, os.path.relpath(p, OUT))
    print(f"bundle: {sum(len(fs) for _, _, fs in os.walk(OUT))} files, "
          f"{os.path.getsize(z):,} B -> {os.path.relpath(z, ROOT)}")


def one(preset, mode, boot):
    """build one preset inside the bundle (subprocess = same as the browser)"""
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "XDJ700.UPD")
    code = ("import sys; sys.path.insert(0, %r); import webpatch as W; W.setup(%r)\n"
            "h = W.build(%r, %r, %r, %r, '1.16', log=lambda *a: None); print('HASH', h)\n"
            % (os.path.join(OUT, "tools", "webpatch"), OUT, STOCK, out, preset, mode))
    r = subprocess.run([sys.executable, "-c", code], cwd=tmp, capture_output=True, text=True)
    h = next((ln.split()[1] for ln in r.stdout.splitlines() if ln.startswith("HASH")), None)
    if not h:
        return None, (r.stdout + r.stderr)[-400:]
    if boot:
        b = subprocess.run([sys.executable, "tools/permanent_build.py", "--emu", out],
                           cwd=ROOT, capture_output=True, text=True)
        if "RESULT: PASS" not in b.stdout:
            return None, "boot test FAILED: " + b.stdout[-300:]
    return h, "boot-tested" if boot else "built"


def hashes(boot, only=None):
    sys.path.insert(0, os.path.join(OUT, "tools", "webpatch"))
    import webpatch as W
    p = os.path.join(SITE, "presets.json")
    db = json.load(open(p)) if os.path.exists(p) else {}
    db["official_sha256"] = "73edec9802da51672257c2599efc04209dc92478fcbaa1a0425b3b122e33f99c"
    for name, (title, _) in W.PRESETS.items():
        for mode in (W.MODES if name in W.NEEDS_MODE else ("-",)):
            k = W.key(name, mode)
            if only and k not in only:
                continue
            h, note = one(name, mode if mode != "-" else "rgb", boot)
            print(f"{k:16s} {note}: {h}", flush=True)
            if h:
                db.setdefault("images", {})[k] = {"title": title, "sha256": h, "check": note}
            else:
                db.get("images", {}).pop(k, None)
    db["bundle_sha256"] = hashlib.sha256(open(os.path.join(SITE, "bundle.zip"), "rb").read()).hexdigest()
    json.dump(db, open(p, "w"), indent=1, sort_keys=True)
    print("->", os.path.relpath(p, ROOT))


if __name__ == "__main__":
    make_bundle()
    a = sys.argv[1:]
    only = None
    if "--only" in a:
        only = set(a[a.index("--only") + 1].split(","))
    if "--hashes" in a or "--boot" in a:
        hashes("--boot" in a, only)
