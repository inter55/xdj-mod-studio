#!/usr/bin/env python3
"""modcheck.py -- do the built modules belong together? Many carry each other's
addresses; one rebuilt alone (or by a test with other flags) leaves the rest pointing
at the wrong words, and nothing else notices (2026-12-29: a stick file was recorded
with a track list module made for a test build of the filter). Asked before every
recording; `python tools/modcheck.py` by hand."""
import os
import struct
import sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build")
# module that holds the address: (its binaries, [(symbols of, names)])
NEEDS = {
    "track lists": (("listinfo/li.bin",), [("trackfilter/tf", ("tf_smart", "set_n"))]),
    "screen look": (("viewengine/ve.bin", "viewengine/ve2.bin"), [
        ("trackfilter/tf", ("tfs_mode",)), ("doubles/db", ("db_msg",)), ("assist/as", ("as_msg",)),
        ("touchfx/tfx", ("tfx_mode", "tfx_eff", "bu_sel")), ("hotcue8/hc", ("hc_mkt",)), ("phasemeter/pm", ("pm_mode",))]),
    "UTILITY": (("utility/ut.bin",), [("trackfilter/tf", ("tf_prev",)), ("phasemeter/pm", ("pm_mode",))]),
    "set recorder": (("setrec/sr.bin",), [("touchfx/tfx", ("tfx_fine",))]),
    "hot cues": (("hotcue8/hc.bin",), [("touchfx/tfx", ("tfx_mode",))]),
    "hot cue swipe": (("hcpad/hp.bin",), [("touchfx/tfx", ("tfx_mode",)), ("hotcue8/hc", ("hc_recarm",))]),
}


def problems():
    out = []
    for name, (bins, deps) in NEEDS.items():
        try:
            code = b"".join(open(os.path.join(R, b), "rb").read() for b in bins)
        except OSError:
            continue
        for f, names in deps:
            try:
                s = {p[2].lstrip("_"): int(p[0], 16) for p in map(str.split, open(os.path.join(R, f + ".syms"))) if len(p) == 3}
            except OSError:
                continue
            for n in names:
                if n in s and struct.pack("<I", s[n]) not in code and struct.pack("<I", s[n] | 0xA0000000) not in code:
                    out.append(f"{name} was built for another {f} ({n} is at {s[n]:#x} now)")
    return out


if __name__ == "__main__":
    p = problems()
    print("\n".join(p) or "modules belong together")
    sys.exit(bool(p))
