#!/usr/bin/env python3
"""verify_install.py MACHINE.pkl -- after a mock install (mock_install.py),
check the emulated deck's RAM holds exactly what every installer meant to
put there: each mod's code/data bytes, and each hook pointing at our code.
"""
import os
import struct
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools"), os.path.join(ROOT, "mods")]
os.chdir(ROOT)
from emu.machine import Machine          # noqa: E402


def main():
    m = Machine.load(sys.argv[1])
    mem = m.mem
    ok = True

    def region(name, base, want, skip=()):
        nonlocal ok
        got = bytes(mem.r8(base + i) for i in range(len(want)))
        bad = [i for i in range(len(want)) if got[i] != want[i] and (base + i) not in skip]
        print(f"  {'ok  ' if not bad else 'FAIL'} {name:22s} {len(want):6d} B @ {base:#010x}"
              + (f"  first diff +{bad[0]:#x}" if bad else ""))
        ok &= not bad

    def hook(name, pool, want):
        nonlocal ok
        v = mem.r32(pool)
        good = v == want if not callable(want) else want(v)
        print(f"  {'ok  ' if good else 'FAIL'} hook {name:17s} [{pool:#010x}] = {v:#010x}")
        ok &= good

    # 5w new look: first on every hook. Check it, then step its hooks aside
    # so the checks below see the heads the other mods left.
    sys.path.insert(0, os.path.join(ROOT, "tools", "viewengine"))
    import viewengine_apply as VA
    vs = VA.syms()
    if mem.r32(VA.FLUSH) == vs["ve_entry"]:
        code = open("build/viewengine/ve.bin", "rb").read()
        region("new look engine", vs["ve_head"], code, set(range(vs["ve_on"] & ~0xFFF, vs["end"]))
               | {a for k in ("ve_prev", "ve_tprev", "ve_ttprev", "ve_on", "ve_blob", "ve_blob7", "ve_blob8",
                              "ve_clk_s", "ve_clk_sys", *VA.NUMS) for a in range(vs[k], vs[k] + 4)}
               | set(range(vs["ve_lz"], vs["ve_lz"] + 96)))
        region("new look engine, part 2", VA.CODE2, open("build/viewengine/ve2.bin", "rb").read())
        for n_, p_, w_ in (("look text 1", VA.TPOOLS[0], vs["ve_txt"]), ("look text 2", VA.TPOOLS[1], vs["ve_txt"]),
                           ("look touch", VA.TOUCH, vs["ve_touch"]), *((f"look covers {q_ + 1}", VA.ARTS[q_], vs["ve_artid"]) for q_ in range(3)),
                           ("look painter", VA.PAINT, vs["ve_paint"])):
            hook(n_, p_, w_)
        g_ = mem.r32(vs["ve_lz_bad"]) == 0
        print(f"  {'ok  ' if g_ else 'FAIL'} look screens unpacked: {mem.r32(vs['ve_lz_done'])}")
        ok &= g_
        mem.w32(VA.FLUSH, mem.r32(vs["ve_prev"]))
        mem.w32(VA.TOUCH, mem.r32(vs["ve_ttprev"]))
        for p_ in VA.TPOOLS:
            mem.w32(p_, mem.r32(vs["ve_tprev"]))
        [mem.w32(q_, VA.ART0) for q_ in VA.ARTS]
        mem.w32(VA.PAINT, VA.PAINT0)
    # 5q BPM + key in the lists: next on the display hook; same treatment
    import listinfo as LI
    if os.path.exists("build/listinfo/li.syms"):
        li_ = LI.syms()
        if mem.r32(LI.FLUSH) == li_["li_entry"]:
            region("track list BPM + key", LI.BASE, LI.code(), set(range(li_["li_prev"], li_["li_prev"] + 4)))
            hook("track list rows", LI.COL, li_["li_col"])
            mem.w32(LI.FLUSH, mem.r32(li_["li_prev"]))
        else:
            hook("track list rows (off)", LI.COL, LI.COL0)
    # 5o set recorder: panel hook (behind the beat-jump retry) and the screen loop
    if os.path.exists("build/setrec/sr.syms"):
        sr_ = {ln.split()[2].lstrip("_"): int(ln.split()[0], 16) for ln in open("build/setrec/sr.syms")}
        if mem.r32(0x08D79160) == sr_["sr_tick_entry"]:
            region("set recorder", sr_["sr_touch_entry"], open("build/setrec/sr.bin", "rb").read(),
                   {a + i for a in (sr_["sr_prev_touch"], sr_["sr_prev_tick"], sr_["sr_on"], sr_["sr_state"]) for i in range(4)})
            at_ = 0x08D5278C
            if mem.r32(at_) != sr_["sr_touch_entry"]:
                at_ = {ln.split()[2]: int(ln.split()[0], 16) for ln in open("build/bjqueue/bj.syms")}["_bj_prev"]
            hook("set recorder panel hook", at_, sr_["sr_touch_entry"])
            mem.w32(at_, mem.r32(sr_["sr_prev_touch"])); mem.w32(0x08D79160, mem.r32(sr_["sr_prev_tick"]))
    # 5s set helpers: next on both hooks, as below
    if os.path.exists("build/assist/as.syms"):
        import assist_test as AT
        as_ = AT.syms()
        if mem.r32(0x08C92E20) == as_["as_entry"]:
            region("set helpers", as_["as_entry"], open("build/assist/as.bin", "rb").read(),
                   {a + i for a in (as_["as_prev"], as_["as_prev_touch"], as_["as_opts"], as_["as_msg"]) for i in range(4)})
            mem.w32(0x08C92E20, mem.r32(as_["as_prev"]))
            at_ = 0x08D5278C
            if mem.r32(at_) != as_["as_touch_entry"]:
                at_ = {ln.split()[2]: int(ln.split()[0], 16) for ln in open("build/bjqueue/bj.syms")}["_bj_prev"]
            hook("set helpers touch", at_, as_["as_touch_entry"])
            mem.w32(at_, mem.r32(as_["as_prev_touch"]))
    # 5p instant doubles: next on both hooks (touch: behind the beat-jump retry)
    if os.path.exists("build/doubles/db.syms"):
        import doubles_test as DT
        db_ = DT.syms()
        if mem.r32(0x08C92E20) == db_["db_entry"]:
            region("instant doubles", db_["db_entry"], open("build/doubles/db.bin", "rb").read(),
                   set(range(db_["db_prev"], db_["db_prev"] + 4)) | set(range(db_["db_prev_touch"], db_["db_prev_touch"] + 4)))
            mem.w32(0x08C92E20, mem.r32(db_["db_prev"]))
            at_ = 0x08D5278C
            if mem.r32(at_) != db_["db_touch_entry"]:
                bj_ = {ln.split()[2]: int(ln.split()[0], 16) for ln in open("build/bjqueue/bj.syms")}
                at_ = bj_["_bj_prev"]
            hook("instant doubles touch", at_, db_["db_touch_entry"])
            mem.w32(at_, mem.r32(db_["db_prev_touch"]))
    import rgb_overview as RO
    import rgb_detail as RD
    import vredirect as VR
    import mysettings as MS
    import perform_pads as PP
    import theme_switch as TS

    # 5c colour over LINK (tools/linkrgb.py) re-points the cave's COPY5
    # pool word to its own snapshot routine and the centre painter pool to
    # its lcol (which goes on to DCAVE); accept either state
    import linkrgb as LR
    lr_code, lr_ent = LR.build()
    lr_snapw = LR.overview_pool_word()
    lr_on = mem.r32(LR.POOL_OPEN) == lr_ent["lopen"]
    for a, b in RO.plan(RO.MODES["rgb"])[1]:
        if lr_on and lr_snapw <= a < lr_snapw + 4:
            continue
        if a == RO.MODE_ADDR:                 # any installed style is fine
            if mem.r8(a) not in RO.MODES.values():
                print(f"  FAIL waveform mode byte {mem.r8(a):#x}")
                ok = False
            continue
        if mem.r8(a) != b and not (RO.SNAP <= a < RO.SNAP + 0x44000):
            print(f"  FAIL overview byte {a:#x}")
            ok = False
            break
    else:
        print("  ok   overview cave + snapshot routine")
    region("centre (DCAVE)", RD.DCAVE, RD.dcave_bytes())
    if lr_on:
        region("LINK colours module", LR.LBASE, lr_code)
        hook("LINK snapshot", lr_snapw, lr_ent["snap"])
        hook("LINK centre", LR.CENTRE_POOL, lr_ent["lcol"])
        for i_, (p_, w_, _) in enumerate(LR.READ_HOOKS):
            hook(f"LINK read {i_}", p_, lr_ent[f"lrs{i_}"])
        hook("LINK enable", LR.V["EN"], 3)
    else:
        print("  --   LINK colours not installed")
        hook("centre painter", RD.POOL, RD.DCAVE)
    cwb, _cws = RD.cw_build()
    region("centre colour module", RD.CW_BASE, cwb)
    region("PERFORM strip adapter", RD.DCAVE2, RD.dcave2_bytes())
    for name_, a_, v_ in (("centre insn", RD.INSN, RD.INSN_NEW),
                          ("centre row patch", RD.ROWINC[0], RD.ROWINC[2]),
                          ("PERFORM strip insn", RD.INSN2, RD.INSN2_NEW),
                          ("PERFORM strip row patch", RD.ROWINC2[0], RD.ROWINC2[2])):
        g_ = mem.r16(a_) == v_
        print(f"  {'ok  ' if g_ else 'FAIL'} {name_} [{a_:#x}] = {mem.r16(a_):#06x}")
        ok &= g_
    for a, b in VR.plan():
        if mem.r8(a) != b and a != VR.HOOK and not (VR.HOOK <= a < VR.HOOK + 4):
            print(f"  FAIL versions byte {a:#x}")
            ok = False
            break
    else:
        print("  ok   versions code")
    fb = mem.r8(PP.FEATB)                 # installer-chosen hidden-tab bits
    print(f"  ok   PERFORM hidden-tab bits (FEATB) = {fb:#x}")
    # PDKW (PST+56): the stub, or the light add-on's ink flip (5l re-arms it)
    pdk = mem.r32(PP.PDKW)
    lt_pdk = None
    try:
        for ln in open("build/lighttext/lt.syms"):
            a_, _, n_ = ln.split()
            if n_ == "_lt_pdk":
                lt_pdk = int(a_, 16)
    except OSError:
        pass
    g_ = pdk in (PP.PDKSTUB, lt_pdk)
    print(f"  {'ok  ' if g_ else 'FAIL'} PERFORM ink hook (PDKW) = {pdk:#x}")
    ok &= g_
    for base, blob in PP.blobs(fb):
        # PBUSY (PST+63) = the pads' runtime re-entrancy latch (1 while a
        # flush is in progress, so a snapshot can catch it set)
        region("PERFORM pads", base, blob,
               skip=set(range(PP.PDKW, PP.PDKW + 4)) | {PP.PBUSY}
               # the pads' exit literal: TOUCH FX chains in there (checked below)
               | set(range(PP.pbo_lit(), PP.pbo_lit() + 4)))
    import utility as UT                  # UTILITY rows (5u)
    _, us = UT.build()
    for p_ in UT.POOLS:
        hook("UTILITY table", p_, us["ut_tab"])
    hook("UTILITY count", UT.COUNT, UT.STOCK_N + UT.NOURS)
    if "ut_tick" in us:
        hook("linked decks tick", UT.TICK, us["ut_tick"])
    ub = UT.image(bytes(mem.r8(us["ut_tab"] + i) for i in range(UT.STOCK_N * UT.REC)))[1]
    region("UTILITY module", us["ut_head"], ub,
           skip=range(us["ut_tab"], us["ut_tab"] + (UT.STOCK_N + UT.NOURS) * UT.REC))
    _tfx_touch = None
    try:
        for ln in open("build/touchfx/tfx.syms"):
            a_, _, n_ = ln.split()
            if n_ == "_tfx_touch_entry":
                _tfx_touch = int(a_, 16)
    except OSError:
        pass
    # hot-cue swipe module (tools/hcpad, in 1.1): it chains in FRONT of the
    # pads' touch hook, so the pool holds hp_touch_entry and hp_prev_touch
    # holds the pads' own hook. Without this the verifier failed a correct
    # install (2026-11-18).
    _hp = {}
    try:
        for ln in open("build/hcpad/hp.syms"):
            a_, _, n_ = ln.split()
            _hp[n_.lstrip("_")] = int(a_, 16)
    except OSError:
        pass
    _hp_touch = _hp.get("hp_touch_entry")
    _hc_touch_entry = _hc_tprev = None
    try:
        for ln in open("build/hotcue8/hc.syms"):
            a_, _, n_ = ln.split()
            if n_ == "_hc_tentry":
                _hc_touch_entry = int(a_, 16)
            elif n_ == "_hc_tprev":
                _hc_tprev = int(a_, 16)
    except OSError:
        pass
    # TRACK FILTER screen (5t, installed last): in FRONT of both chains
    import trackfilter as TFL
    tfi, tfs = TFL.build()
    tf_in = mem.r32(tfs["tf_head"]) == TFL.MAGIC

    # title-bar key + double-tap MT (5y, after the filter): in FRONT of both
    _tk = {}
    try:
        for ln in open("build/titlekey/tk.syms"):
            a_, _, n_ = ln.split()
            _tk[n_.lstrip("_")] = int(a_, 16)
    except OSError:
        pass
    # the beat-jump retry (5j) goes in after the title key = in front of it
    _bj = {}
    try:
        for ln in open("build/bjqueue/bj.syms"):
            a_, _, n_ = ln.split()
            _bj[n_.lstrip("_")] = int(a_, 16)
    except OSError:
        pass
    _t0 = mem.r32(0x08D5278C)
    if _bj and _t0 == _bj["bj_entry"]:
        _t0 = mem.r32(_bj["bj_prev"])
    tk_in = bool(_tk) and _t0 == _tk["tk_touch_entry"]
    if tk_in:
        print("  ok   title-bar key in front of the touch chain")
        tkb = open("build/titlekey/tk.bin", "rb").read()
        live_tk = set()
        for k in ("tk_prev", "tk_prev_touch", "tk_mode"):
            live_tk |= set(range(_tk[k], _tk[k] + 4))
        bad = [i for i in range(len(tkb))
               if _tk["tk_entry"] + i not in live_tk
               and mem.r8(_tk["tk_entry"] + i) != tkb[i]]
        print(f"  {'ok  ' if not bad else 'FAIL'} title-bar key code ({len(tkb)} B)")
        ok &= not bad

    bj_in = bool(_bj) and mem.r32(0x08D5278C) == _bj["bj_entry"]
    if bj_in:
        bjb = open("build/bjqueue/bj.bin", "rb").read()
        live_bj = set(range(_bj["bj_prev"], _bj["bj_prev"] + 4))
        bad = [i for i in range(len(bjb)) if _bj["bj_entry"] + i not in live_bj
               and mem.r8(_bj["bj_entry"] + i) != bjb[i]]
        pools = (mem.r32(0x08D43440) == _bj["bj_r0"] and mem.r32(0x08D43444) == _bj["bj_r1"])
        print(f"  {'ok  ' if not bad and pools else 'FAIL'} beat-jump retry code + "
              f"handler pools ({len(bjb)} B)")
        ok &= not bad and pools

    def touch_head():
        t = mem.r32(0x08D5278C)
        if bj_in and t == _bj["bj_entry"]:
            t = mem.r32(_bj["bj_prev"])
        if tk_in and t == _tk["tk_touch_entry"]:
            t = mem.r32(_tk["tk_prev_touch"])
        if tf_in and t == tfs["tfs_touch_entry"]:
            t = mem.r32(tfs["tfs_prev_touch"])
        return t
    for pool, old, new in PP.hooks():
        if pool == 0x08C92E20:            # flush hook: hot cues -> phase? -> pads
            continue
        if pool == 0x08D5278C and (tf_in or tk_in or bj_in) and touch_head() != mem.r32(pool):
            t = touch_head()
            if t in (new, _tfx_touch, _hp_touch):
                print(f"  ok   touch chain front (filter / title key / beat-jump retry) reaches {t:#x}")
                continue
        if pool == 0x08D5278C and _tfx_touch and mem.r32(pool) == _tfx_touch:
            continue                      # TOUCH FX in front: checked below
        if pool == 0x08D5278C and _hp_touch and mem.r32(pool) == _hp_touch:
            # hcpad -> (hot cues' touch entry -> hc_tprev ->) the pads' hook
            head = mem.r32(_hp["hp_prev_touch"])
            if head == _hc_touch_entry:
                head = mem.r32(_hc_tprev)
            if head == new:
                print(f"  ok   PERFORM pads touch hook behind the hot-cue "
                      f"swipe ({_hp_touch:#x})")
                continue
        hook("PERFORM pads", pool, new)
    # theme switching: code (entry word = on-switch) + tables. Only when
    # the install profile selected it: deck_session --no-themes leaves the
    # whole (surveyed all-zero) area untouched, which is a correct install,
    # not a broken theme module (false FAIL until 2026-11-23).
    (cb, code), (db, data) = TS.plan(TS.default_names())
    if any(mem.r8(cb + i) for i in range(len(code))):
        region("theme switch code", cb, code)
        region("theme tables", db, data, skip=range(db + 32, db + 52))
    else:
        print("  ok   theme switching not installed (not selected)")
    # hot cue pages: hooked into the flush chain
    syms = {}
    for ln in open("build/hotcue8/hc.syms"):
        a, _, n = ln.split()
        syms[n.lstrip("_")] = int(a, 16)
    flush = mem.r32(0x08C92E20)
    # optional heads in front of the hot cues (each chains to what was live
    # when it was installed): light add-on (lt_prev), TOUCH FX
    # (tfx_prev_flush), phase meter (pm_prev). Walk them to the hot cues.
    def _syms(path):
        d = {}
        try:
            for ln in open(path):
                a, _, n = ln.split()
                d[n.lstrip("_")] = int(a, 16)
        except OSError:
            pass
        return d
    pm = _syms("build/phasemeter/pm.syms")
    lt = _syms("build/lighttext/lt.syms")
    tf = _syms("build/touchfx/tfx.syms")
    heads = {pm.get("pm_entry"): ("phase meter", pm.get("pm_prev")),
             lt.get("lt_flush"): ("light add-on", lt.get("lt_prev"))}
    if tf_in:
        heads[tfs["tfs_flush_entry"]] = ("TRACK FILTER screen", tfs["tfs_prev_flush"])
    if _tk:
        heads[_tk["tk_entry"]] = ("title-bar key", _tk["tk_prev"])
    heads.pop(None, None)
    for _ in range(6):
        if flush not in heads:
            break
        name, prevp = heads[flush]
        print(f"  ok   {name} in the flush chain")
        flush = mem.r32(prevp)
    print(f"  {'ok  ' if flush == syms['hc_entry'] else 'FAIL'} flush chain reaches the hot cues ({flush:#x})")
    ok &= flush == syms["hc_entry"]
    if tf and mem.r32(tf["tfx_flush_entry"]) == int.from_bytes(
            open("build/touchfx/tfx.bin", "rb").read()[:4], "little"):
        tb = open("build/touchfx/tfx.bin", "rb").read()
        skip = set()
        for k in ("tfx_prev_flush", "tfx_prev_touch", "tfx_live", "tfx_ver"):
            skip |= set(range(tf[k], tf[k] + 4))
        region("TOUCH FX screen", tf["tfx_flush_entry"], tb, skip=skip)
        region("BUILD UP", tf["bu_head"], open("build/touchfx/bu.bin", "rb").read(),
               skip={a + i for a in (tf["bu_sel"], tf["bu_len"]) for i in range(4)})
        region("presets + ECHO OUT", tf["ps_head"], open("build/touchfx/ps.bin", "rb").read())
        b = mem.r32(PP.pbo_lit())
        g = b == tf["tfx_flush_entry"] and mem.r32(tf["tfx_prev_flush"]) == PP.ORIG_BLIT
        print(f"  {'ok  ' if g else 'FAIL'} TOUCH FX flush entry behind the pads ({b:#x})")
        ok &= g
        t = touch_head()
        pads_touch = PP.hooks()[0][2]
        g = (t == tf["tfx_touch_entry"] and
             mem.r32(tf["tfx_prev_touch"]) in (pads_touch, _hp_touch))
        print(f"  {'ok  ' if g else 'FAIL'} TOUCH FX touch hook -> pads ({t:#x})")
        ok &= g
        e = mem.r32(tf["tfx_engine"])
        d = getattr(mem.dev, "dspemu", None)
        call = d.bus.read(0xC0008D64, 4) if d is not None else None
        g = e == 2 and (call is None or call == 0x00ACEC10) and mem.r16(0x08D36B3A) == 0x0009
        print(f"  {'ok  ' if g else 'FAIL'} TOUCH FX engine flag {e}, DSP call word "
              f"{call if call is None else hex(call)}, BD8 store NOP {mem.r16(0x08D36B3A):#06x}")
        ok &= g
        if d is not None:
            for at, f in ((0xC005F4C0, "stub.bin"), (0xC1F40000, "fxe.bin")):
                fx = open(f"build/fxe/{f}", "rb").read()
                got = bytes(d.bus.read(at + i, 1) for i in range(len(fx)))
                print(f"  {'ok  ' if got == fx else 'FAIL'} DSP FX engine {f} at {at:#x} ({len(fx)} B)")
                ok &= got == fx
    prev = mem.r32(syms["hc_prev"])
    pads_flush = [n for p, o, n in PP.hooks() if p == 0x08C92E20][0]
    print(f"  {'ok  ' if prev == pads_flush else 'FAIL'} chain: hot cues -> {prev:#x} (pads)")
    ok &= prev == pads_flush
    # TRACK FILTER (5t, opt-in): checked when its module is in RAM
    if tf_in:
        skip = set()
        for k in ("tfs_prev_flush", "tfs_prev_touch", "tfs_prev_txt"):
            skip |= set(range(tfs[k] - tfs["tf_head"], tfs[k] - tfs["tf_head"] + 4))
        region("TRACK FILTER module", tfs["tf_head"], tfi, skip={tfs["tf_head"] + i for i in skip})
        hook("TRACK FILTER prev", tfs["tf_prev"], TFL.STOCK_COPY)
        for p_ in TFL.POOLS:
            hook("TRACK FILTER copy", p_, tfs["tf_copy"])
        for p_ in TFL.TEXT_POOLS:
            hook("TRACK FILTER text hook", p_, tfs["tfs_txt_entry"])
    import artguard
    g = artguard.installed(mem)
    print(f"  {'ok  ' if g else 'FAIL'} album cover guard")
    ok &= g
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
