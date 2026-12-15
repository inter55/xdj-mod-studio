#!/usr/bin/env python3
"""Built-in checks for a shipped app (run by CI on the Windows build):
    "XDJ Mod Studio.exe" --run-tool tools/win_selftest.py
Needs no firmware and no deck. Exit code 0 = every check passed."""
import os
import sys
import tempfile
import traceback

# run from the project folder (the app's repo/ copy) whatever the cwd
os.chdir(os.environ.get("XDJ_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [".", "tools"]
FAILS = []


def check(name):
    def wrap(fn):
        try:
            msg = fn()
            print(f"PASS {name}" + (f": {msg}" if msg else ""), flush=True)
        except Exception:
            FAILS.append(name)
            print(f"FAIL {name}\n" + traceback.format_exc(), flush=True)
        return fn
    return wrap


@check("SH-4 emulator core (C library)")
def _():
    from emu import fastcpu
    lib = fastcpu.load_lib()
    assert lib is not None, "fastcore library did not load"
    return os.path.basename(fastcpu.LIB)


@check("audio-chip (C674x) core (C library)")
def _():
    from emu.c6x import cfast
    lib = cfast.load_lib()
    assert lib.c6x_sizeof_ins() > 0
    return f"{len(cfast.OPS)} ops"


@check("audio-chip decoder (tic6x objdump)")
def _():
    from emu.c6x import decode
    # 8 x NOP (0x00000000) in one fetch packet
    res = decode.decode_bytes(bytes(32), 0)
    assert len(res) >= 1, "objdump returned nothing"
    return f"{len(res)} insns via {os.path.basename(decode.OBJDUMP)}"


@check("emulator starts (QEMU + its libraries)")
def _():
    # 2026-12-15 (Reddit): QEMU said "failed loading SDL3 library" and quit
    # on every Windows PC -- its SDL2.dll is a shim that loads SDL3.dll at
    # run time and the build never shipped that. Start it for real: still
    # running after a few seconds = every library it needs is there.
    import subprocess
    import time
    from emu import qemu_app
    exe = qemu_app.qemu_bin()
    assert exe and os.path.isfile(exe), "no QEMU in the app"
    q = os.path.dirname(exe)
    if os.path.isfile(os.path.join(q, "SDL2.dll")) and b"SDL3" in open(os.path.join(q, "SDL2.dll"), "rb").read():
        assert os.path.isfile(os.path.join(q, "SDL3.dll")), "SDL2.dll needs SDL3.dll, which is missing"
    p = subprocess.Popen([exe, "-M", "none", "-display", "none", "-S", "-nodefaults", "-monitor", "none"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    t0 = time.time()
    while time.time() - t0 < 4 and p.poll() is None:
        time.sleep(0.2)
    if p.poll() is None:
        p.kill(); p.wait()
        return os.path.basename(exe) + " runs"
    out = p.stdout.read().decode("utf-8", "replace").strip()
    raise AssertionError(f"QEMU quit at once (code {p.returncode}): {out[-300:]}")


@check("deck USB library (hidapi)")
def _():
    import hid
    n = len(hid.enumerate())
    return f"{n} HID devices visible"


@check("deck shell lock + pacing files")
def _():
    d = tempfile.mkdtemp()
    os.environ["XDJ_SHELL_LOCK"] = os.path.join(d, "lock")
    os.environ["XDJ_SHELL_STAMP"] = os.path.join(d, "stamp")
    import importlib
    import xdj700_usb_shell as S
    importlib.reload(S)
    S._lock()
    S._stamp()
    assert os.path.exists(os.environ["XDJ_SHELL_STAMP"])


@check("PERFORM pad fonts")
def _():
    import aafont
    a = aafont._render("A", aafont.NEUE, 10, 14)
    assert a.shape[0] == 14 and a.max() > 0.5
    return aafont._font_file(aafont.NEUE, 10)[0]


@check("prebuilt deck code")
def _():
    outs = ["build/hotcue8/hc.bin", "build/stems/sm.bin", "build/xflac/vfile.bin",
            "build/themesw/ts.bin", "build/themesw/ts.syms", "build/centre/cw.bin",
            "build/keyshift/ksh.bin", "build/phasemeter/pm.bin"]
    missing = [o for o in outs if not os.path.exists(o)]
    assert not missing, f"missing {missing}"
    return f"{len(outs)} modules"


@check("deck installer plans (no deck needed)")
def _():
    # (PERFORM pads need pad art from the user's own firmware: not here)
    import rgb_overview as RO
    import vredirect as VR
    n = len(VR.plan())
    return f"overview mode byte @ {RO.MODE_ADDR:#x}, versions plan {n} bytes"


@check("firmware home")
def _():
    from emu import fwhome
    return fwhome.home()


print("RESULT:", "PASS" if not FAILS else "FAIL " + ", ".join(FAILS), flush=True)
sys.exit(1 if FAILS else 0)
