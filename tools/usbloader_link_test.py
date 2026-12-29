"""usbloader_link_test.py -- the stick loader's LINK entry point (ld_link,
pool 0x08D7A24C, docs/LINK_STICK_LOADER.md) in the single-deck emulator.
Nothing here touches a deck.

The old emulator has no network, so there is no real peer. What it CAN run
for real: the deck's own main task (Tot_MainTASK) receiving the message
"remote device mounted and analysed" (0x138C) from its mailbox, its handler
FUN_08D799FA calling the state setter through the hooked pool word with
(player, device, 2), our wrapper calling the stock setter first, then the
loader opening <letter>:/XDJMODS/PACK.BIN with the GENERIC fopen/fread (the
calls the LINK colour mod reads the peer's stick with) on its private stack
and replaying the pack. The message is posted with the firmware's own
sender 0x08D84452 (host call). The "remote" mount-table entry is faked:
player 2, USB, letter = the drive of the stick in THIS deck (device type 3,
not NFS type 5 -- the NFS read itself needs the two-deck QEMU test).

From cache/emu_dsp_mounted6.pkl (real audio chip, no mods): the loader goes
in RAM with ONLY the LINK pool armed, then a stick with XDJMODS/PACK.BIN is
mounted (the local trigger stays stock, so nothing applies at mount), then:

  noletter  remote entry without a drive letter -> LS_LETTER, nothing written
  track     track-length word faked non-zero  -> LS_TRACK, nothing written
  state1    the eject message (0x3F2, state 1) -> ignored
  good      0x138C for player 2 / USB          -> LS_DONE, every byte the
            cable install wrote is there (runtime words excepted)
  again     a second 0x138C                    -> LS_SKIP, no second replay
  play      unplug, insert cache/stick7.img, browse + load its analysed
            track: the deck loads and plays with every mod in RAM

NOFILE=1: the stick has no pack -> LS_NOFILE, done stays 0 (a later mount
can still deliver).

Usage: PACK=... LOG=... .venv/bin/python tools/usbloader_link_test.py
"""
import os
import shutil
import struct
import sys
import tempfile
import time

sys.path[:0] = [".", "tools"]
from emu.machine import Machine  # noqa: E402
from emu import panl  # noqa: E402
import stick_pack as SP  # noqa: E402

OUT = "build/usbloader"
POOL_LOCAL, STOCK_OPEN = 0x08DE39A4, 0x08DDF53C
POOL_LINK, STOCK_SETTER = 0x08D7A24C, 0x08CF4876
SENDER = 0x08D84452            # (code, mbx, r6 -> +20, r7 -> +36, [sp] -> +40..)
MAIN_MBX = 0x0A8BCD5C          # Tot_MainTASK's mailbox id
MTAB = 0x0A8BE6A8              # mount table: +pl*0x3fc +dev*0xa4; +4 letter, +8 state
TRACK_LEN = 0x0BA3C050
HALT = 0x0F300000
PACK = os.environ.get("PACK", "/tmp/PACK.BIN")
LOG = os.environ.get("LOG", "/tmp/stick_wlog.bin")
LS = ["IDLE", "NOFILE", "BADDEV", "HEADER", "DONE", "TRACK", "ARGS", "LETTER",
      "BUSY", "SKIP"]
PL, DEV = 2, 3


def syms():
    s = {}
    for line in open(os.path.join(OUT, "ld.syms")):
        a, _, n = line.split()
        s[n.lstrip("_")] = int(a, 16)
    return s


def runtime_words():
    out = set()
    for name, path in (("_pm_draws", "build/phasemeter/pm.syms"),
                       ("_ksh_flag", "build/keyshift/ksh.syms"),
                       ("_ksh_status", "build/keyshift/ksh.syms"),
                       ("_ksh_flag", "build/fxe/ksh.syms"), ("_ksh_status", "build/fxe/ksh.syms"),
                       ("_tfx_ver", "build/touchfx/tfx.syms"), ("_tfx_live", "build/touchfx/tfx.syms"),       # redraw counter, effects of the engine found
                       ("_ve_on", "build/viewengine/ve.syms")):      # ut.c holds the look back until the settings are read; checked at the end
        try:
            for line in open(path):
                x, _, nm = line.split()
                if nm == name:
                    out |= set(range(int(x, 16), int(x, 16) + 4))
        except OSError:
            pass
    try:                                               # the set recorder records from its first moment: its ring and counters
        _s = {q[2]: int(q[0], 16) for q in map(str.split, open("build/setrec/sr.syms"))}
        out |= set(range(_s["_sr_touch_entry"] + os.path.getsize("build/setrec/sr.bin"), _s["_end"])) | set(range(_s["_sr_state"], _s["_sr_state"] + 4))
    except OSError:
        pass
    # the stems hook's own state words, changed by every stick read after the
    # replay (local statics, so not in sm.syms): read them from sm.elf
    import subprocess
    try:
        nm = subprocess.run(["work/sh-tools/bin/sh-elf-nm", "build/stems/sm.elf"],
                            capture_output=True, text=True).stdout
        for line in nm.splitlines():
            x, _, n = line.split()
            if n in ("_armed", "_pmask_seen"):
                out |= set(range(int(x, 16), int(x, 16) + 4))
    except (OSError, ValueError):
        pass
    return out


def expected():
    fin = {}
    for r in SP.runs(SP.read_log(LOG)):
        if r[0] == "call":
            continue
        a, _o, n = r
        for k, v in enumerate(n):
            fin[a + k] = v
    return fin


def main():
    from emu.usbdisk import open_disk
    from emu.usbhost import MassStorage
    t0 = time.time()
    nofile = bool(os.environ.get("NOFILE"))
    s = syms()
    img = open(os.path.join(OUT, "ld.bin"), "rb").read()
    assert img[:4] == b"LDR2" and struct.unpack_from("<I", img, 12)[0] == s["ld_link"], \
        "ld.bin has no LINK entry (+12): run tools/usbloader/build.sh"
    m = Machine.load(os.environ.get("CKPT", "cache/emu_dsp_mounted6.pkl"))
    mem, dev = m.mem, m.mem.dev
    c = m.cpu
    base = s["ld_head"]
    assert mem.r32(POOL_LOCAL) == STOCK_OPEN and mem.r32(POOL_LINK) == STOCK_SETTER
    assert not any(mem.r8(base + i) for i in range(0, 0x10000, 4)), "loader cave not empty"
    for i, b in enumerate(img):
        mem.w8(base + i, b)
    mem.w32(POOL_LINK, s["ld_link"])                 # LINK trigger only
    fin = {} if nofile else expected()
    rt = runtime_words()
    for _l in open("build/viewengine/ve.syms"):      # packed screens: the engine clears each request
        _q = _l.split()
        if len(_q) == 3 and _q[2] == "_ve_lz":
            rt = set(rt) | set(range(int(_q[0], 16), int(_q[0], 16) + 96))

    stick = tempfile.mkdtemp(prefix="link_")
    os.makedirs(os.path.join(stick, "PIONEER"))
    open(os.path.join(stick, "PIONEER", "MYSETTING.DAT"), "wb").write(b"\0" * 160)
    if not nofile:
        os.makedirs(os.path.join(stick, "XDJMODS"))
        shutil.copy(PACK, os.path.join(stick, "XDJMODS", "PACK.BIN"))
    u = dev._usb()
    u.unplug()
    c.run(limit=20_000_000)
    disk = open_disk(stick)
    dev.usb_disk = disk
    u.stick = MassStorage(disk)
    for _ in range(6):
        c.run(limit=250_000_000)
    letter = mem.r8(MTAB + 3 * 0xA4 + 4)
    print(f"stick mounted: local USB letter {chr(letter) if letter else '-'} "
          f"[{time.time()-t0:.0f}s]", flush=True)
    assert letter, "local stick did not mount"

    ST = s["ld_state"]
    snames = ["magic", "calls", "status", "tries", "mask", "bad", "why", "bytes", "done"]
    names = ["lcalls", "ltries", "lpl", "ldev", "lletter", "lstatus", "ltype", "lexits"]

    def link():
        return dict(zip(names, [mem.r32(ST + 36 + 4 * i) for i in range(len(names))]))

    def state():
        return dict(zip(snames, [mem.r32(ST + 4 * i) for i in range(len(snames))]))

    def send(code, pl, dv, err=0):
        """post a message to Tot_MainTASK with the firmware's own sender"""
        for _ in range(2000):                         # a plain task context:
            if (not (c.sr >> 28) & 1 and not (c.sr >> 29) & 1   # not BL / RB
                    and not (c.sr >> 4) & 15                    # interrupts on
                    and not 0x08DF0000 <= c.pc < 0x08E10000):   # not in the kernel
                break
            c.run(limit=20_000)
        n0 = mem.r32(ST + 36)
        print(f"  send {code:#x} at pc {c.pc:#010x} sr {c.sr:#010x}", flush=True)
        saved = {r: getattr(c, r) for r in ("pc", "pr", "gbr", "mach", "macl", "sr")}
        gr = [c.gr(i) for i in range(16)]
        sp = (gr[15] - 0x80) & ~3
        for k in range(20):
            mem.w32(sp + 4 * k, 0)
        mem.w32(sp, dv)                               # -> msg +40
        mem.w32(sp + 4, err)                          # -> msg +44
        c.set_gr(15, sp)
        c.set_gr(4, code)
        c.set_gr(5, mem.r32(MAIN_MBX))
        c.set_gr(6, 0)
        c.set_gr(7, pl)                               # -> msg +36
        c.pr = HALT
        c.pc = SENDER
        res, _ = m.run(limit=200_000_000, stop_on_pc=[HALT])
        ok = res.startswith("pc halt")
        for i, v in enumerate(gr):
            c.set_gr(i, v)
        for r, v in saved.items():
            setattr(c, r, v)
        # the main task may already have handled it inside the call above
        # (the sender wakes it); else wait until the hook has seen it
        for _ in range(60):                           # ... and finished it
            if mem.r32(ST + 36) > n0 and mem.r32(ST + 64) == mem.r32(ST + 36):
                break
            c.run(limit=50_000_000)
        else:
            print(f"  (message {code:#x} not handled by the main task yet)")
            return False
        L = link()
        print(f"    handled: calls {L['lcalls']} tries {L['ltries']} "
              f"status {LS[L['lstatus']]} track len {mem.r32(TRACK_LEN):#x}", flush=True)
        return ok

    ent = MTAB + PL * 0x3FC + DEV * 0xA4
    ok = True

    def chk(label, good):
        nonlocal ok
        print(("  ok   " if good else "CHECK FAIL: ") + label, flush=True)
        ok &= bool(good)

    zero_probe = sorted(a for a in fin if 0x09836000 <= a < 0x0996D000)[:4096]

    def nothing_written():
        return not any(mem.r8(a) for a in zero_probe)

    if not nofile:
        # 1. no drive letter on the remote entry
        mem.w8(ent + 4, 0)
        chk("message sent (no letter)", send(0x138C, PL, DEV))
        L = link()
        chk(f"no letter -> {LS[L['lstatus']]} (calls {L['lcalls']}, pl {L['lpl']}, "
            f"dev {L['ldev']}), nothing written",
            L["lstatus"] == 7 and L["lpl"] == PL and L["ldev"] == DEV and nothing_written())
        chk(f"stock setter ran: remote state word {mem.r32(ent + 8)}", mem.r32(ent + 8) == 2)
        # 2. a track loaded
        mem.w8(ent + 4, letter)
        tl = mem.r32(TRACK_LEN)
        print(f"  track length word before: {tl:#x}")
        mem.w32(TRACK_LEN, 12345)
        send(0x138C, PL, DEV)
        # the deck calls the setter a second time per mount, a little later: with the
        # fake track already gone that call rightly loads the file (2026-12-29)
        n1 = link()["lcalls"]
        for _ in range(60):
            c.run(limit=5_000_000)
            if link()["lcalls"] != n1:
                c.run(limit=20_000_000)
                break
        mem.w32(TRACK_LEN, tl)
        L = link()
        chk(f"track loaded -> {LS[L['lstatus']]}, nothing written",
            L["lstatus"] == 5 and nothing_written() and not state()["done"])
        # 3. eject message (state 1)
        n0 = link()["ltries"]
        send(0x3F2, PL, DEV)
        L = link()
        chk(f"eject message (state 1) ignored: tries {n0} -> {L['ltries']}, "
            f"calls {L['lcalls']}", L["ltries"] == n0 and nothing_written())
        mem.w32(ent + 8, 0)
    # 4. the real thing
    mem.w8(ent + 4, letter)
    send(0x138C, PL, DEV)
    L, S = link(), state()
    print(f"link {L}\nstate {S}  [{time.time()-t0:.0f}s]", flush=True)
    if nofile:
        chk(f"no pack -> {LS[L['lstatus']]}, done {S['done']}",
            L["lstatus"] == 1 and S["done"] == 0)
    else:
        n = struct.unpack_from("<H", open(PACK, "rb").read(), 10)[0]
        # applied by ld_link (the stick-mount entry ld_open never ran: calls 0).
        # The deck itself may call the setter with state 2 once more for the
        # same mount (seen here: the remote USB event bit set by the handler
        # starts another round) -- that second call must be a SKIP.
        chk(f"pack applied over the LINK trigger: applied {S['mask']}/{n}, "
            f"one replay (tries {S['tries']}), stick-mount entry calls {S['calls']}, "
            f"handle type {L['ltype']}; last LINK status {LS[L['lstatus']]}",
            S["done"] == 1 and S["status"] == 4 and S["mask"] == n and S["tries"] == 1
            and S["calls"] == 0 and L["ltype"] == 3 and L["lstatus"] in (4, 9))
        wrong = [a for a, b in fin.items() if mem.r8(a) != b and a not in rt]
        for a in wrong[:8]:
            print(f"   {a:#x}: mem {mem.r8(a):#04x} want {fin[a]:#04x}")
        chk(f"bytes checked {len(fin)}, wrong {len(wrong)}"
            + (f" first {wrong[0]:#x}" if wrong else ""), not wrong)
        chk(f"remote state word {mem.r32(ent + 8)} (stock setter still ran)",
            mem.r32(ent + 8) == 2)
        # 5. again: no second replay
        b0 = S["bytes"]
        send(0x138C, PL, DEV)
        L2, S2 = link(), state()
        chk(f"second message -> {LS[L2['lstatus']]}, no second replay",
            L2["lstatus"] == 9 and S2["bytes"] == b0 and S2["tries"] == S["tries"])
        de = getattr(dev, "dspemu", None)
        if de is not None and any(struct.unpack_from("<H", open(PACK, "rb").read(),
                                                      0x10 + i * SP.ESZ + 16)[0] & SP.F_CALL
                                  for i in range(n)):
            cw = de.bus.read(0xC0008D64, 4)
            chk(f"DSP call word {cw:#010x} (key shift one-shot ran)", cw == 0x00ACEC10)
    shutil.rmtree(stick, ignore_errors=True)

    # 6. the deck still plays: analysed track from cache/stick7.img
    if not nofile and not os.environ.get("NOPLAYTEST"):
        from emu.usbdisk import open_disk as od
        d = dev.dspemu
        u.unplug()
        c.run(limit=20_000_000)
        disk = od(os.environ.get("STICK", "cache/stick7.img"))
        dev.usb_disk = disk
        u.stick = MassStorage(disk)
        for _ in range(6):
            c.run(limit=250_000_000)

        def key(k, nn=15e6):
            dev.panel_frame = panl.build_frame(keys=[k])
            c.run(limit=3_000_000)
            dev.panel_frame = panl.build_frame()
            c.run(limit=int(nn))
        from emu.c6x.dspdev import DSP_PER_SH
        key("DevUSB", 120e6)
        for _ in range(6):
            key("RotaryPush", 80e6)
        d.ratio = DSP_PER_SH
        key("RotaryPush", 300e6)
        st0 = d.bus.read(0x11837BF8, 4)
        c0 = d.bus.read(0x11837CCC, 4)
        n0 = len(d.asp1.out)
        for _ in range(4):
            c.run(limit=100_000_000)
        st1 = d.bus.read(0x11837BF8, 4)
        c1 = d.bus.read(0x11837CCC, 4)
        nz = sum(1 for v in d.asp1.out[n0:] if v)
        chk(f"plays after the LINK apply: DSP state {st0}->{st1}, block counter "
            f"{c0}->{c1}, DAC nonzero {nz}, dsp err {d.error} "
            f"[{time.time()-t0:.0f}s]", st1 == 2 and c1 > c0 and nz > 1000 and not d.error)
    try:
        von = [int(l.split()[0], 16) for l in open("build/viewengine/ve.syms") if l.split()[2] == "_ve_on"][0]
        if von in fin: chk(f"the look is on in the end ({mem.r32(von)})", mem.r32(von) == 1)
    except (OSError, IndexError, NameError):
        pass
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
