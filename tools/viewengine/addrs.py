"""addrs.py -- -D flags for ve.c: where the PERFORM mods keep their state."""
import os, sys
R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
os.chdir(R); sys.path[:0] = [R, R + "/tools"]
import perform_pads as P        # noqa: E402
import rgb_overview as RO       # noqa: E402
import rgb_detail as RD         # noqa: E402
import mysettings as M          # noqa: E402


def syms(mod, name):
    for d in ("build/", "prebuilt/deck/"):
        f = f"{d}{mod}/{name}.syms"
        if os.path.exists(f):
            return {x.split()[2].lstrip("_"): int(x.split()[0], 16) for x in open(f) if len(x.split()) == 3}
    raise SystemExit(f"no {name}.syms")


pm = syms("phasemeter", "pm")
h, t, f = syms("hotcue8", "hc"), syms("touchfx", "tfx"), syms("trackfilter", "tf")
v = {"PM_MODE": pm["pm_mode"], "PM_PREV": pm["pm_prev"], "RGB_SLOT4": RO.SLOT4, "RGB_SLOT5": RO.SLOT5, "RGB_SLOT6": RO.SLOT6, "RGB_SLOT7": RD.SLOT7, "PADS_HEAD": P.PC0, "PST": P.PST, "PMASK": P.PMASK, "FEATB": P.FEATB, "RTKEY": P.RTKEY, "RTMODE": P.RTMODE,
     "HC_RECARM": h["hc_recarm"], "HC_HEAD": h["hc_entry"], "HC_MKT": h["hc_mkt"], "HC_MARKERS": h["hc_markers"],
     "MODEB": RO.MODE_ADDR, "HCCOL": M.MSHCCOL, "MSHIDE": M.MSHIDE, "TFX_MODE": t["tfx_mode"], "TFX_HEAD": t["tfx_flush_entry"], "TFS_MODE": f["tfs_mode"], "TFS_EDIT": f["tfs_edit"],
     **{"TFX_" + k.upper(): t["tfx_" + k] for k in
        ("eff", "x", "y", "depth", "on", "hold", "touching", "active", "engine", "live")}}
print(" ".join(f"-D{k}={a:#x}u" for k, a in v.items()) + " -DREC_CTL=0u")
