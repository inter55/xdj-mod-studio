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
        ("eff", "x", "y", "depth", "on", "hold", "touching", "active", "engine", "live", "fine", "step")}}
v.update({"BU_" + k.upper(): t["bu_" + k] for k in ("sel", "len", "left", "total", "flash", "msg")}, BU_HEAD=t["bu_head"], PS_HEAD=t["ps_head"], PS_SLOT=t["ps_slot"], PS_SAVE=t["ps_save"], PS_PLAY=t["ps_play"], PS_OUT=t["ps_out"], TFX_AUTO=t["tfx_auto"])      # 2.3: BUILD UP
try:                                     # 2.3: instant doubles say what they do in the title line
    d = syms("doubles", "db"); v.update(DB_MSG=d["db_msg"], DB_HEAD=d["db_entry"])
except SystemExit:
    pass
try:                                     # 2.3: set helpers (track end, safety loop, set time)
    d = syms("assist", "as"); v.update(AS_MSG=d["as_msg"], AS_HEAD=d["as_entry"], AS_OPTS=d["as_opts"], AS_PHN=d["as_phn"], AS_PVER=d["as_pver"], AS_PCOL=d["as_pcol"], AS_PAL=d["as_pal"])
except SystemExit:
    pass
print(" ".join(f"-D{k}={a:#x}u" for k, a in v.items()) + " -DREC_CTL=0u")
