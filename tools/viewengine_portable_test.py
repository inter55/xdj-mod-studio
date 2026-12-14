"""viewengine_portable_test.py -- every look must build on a PC with none of
this Mac's fonts and without this Mac's music library."""
import os
import sys
sys.path[:0] = [".", "tools", "tools/viewengine", "studio"]
from PIL import ImageFont                                        # noqa: E402
import aafont                                                    # noqa: E402
ARIAL = "/System/Library/Fonts/Supplemental/Arial%s.ttf"          # = what aafont picks on Windows
aafont._font_file = lambda p, i: (ARIAL % ("" if i in (0, 1) else " Bold"), 0)
real, home = ImageFont.truetype, os.path.realpath("tools/fonts")


def only_ours(f=None, *a, **k):
    if isinstance(f, str) and not os.path.realpath(f).startswith(home) and "DejaVu" not in f and "Arial" not in f:
        raise OSError("font that only this computer has: " + f)
    return real(f, *a, **k)


ImageFont.truetype = only_ours
import builtins                                                  # noqa: E402
ro = builtins.open


def no_library(f, *a, **k):
    if isinstance(f, str) and "Rekordbox" in f:
        raise OSError("this computer's own music library: " + f)
    return ro(f, *a, **k)


builtins.open = no_library
import screen_spec as S                                          # noqa: E402
import viewstyles as VS                                          # noqa: E402
bad = 0
for v in ["3000", "1500x", *VS.STYLES, *S.PRESETS]:
    for p in (False, True):
        try:
            n = len(VS.compile_view(v, p)[0])
            print("ok  ", v, "PERFORM" if p else "main", n)
        except Exception as e:                                   # noqa: BLE001
            bad += 1
            print("FAIL", v, "PERFORM" if p else "main", repr(e)[:160])
print("RESULT:", "FAIL" if bad else "PASS")
sys.exit(bad > 0)
