#!/usr/bin/env python3
"""tweaks.py -- shared plan for tools/tweaks (tw.c): QUANTIZE BEAT VALUE
(and the next small engine tweaks). Used by the emulator tests and by
tools/tweaks_apply.py (deck). RAM only, reboot = stock.

Convert pool words FUN_08C1F6C2 is called through (hot cue next /
previous share 0x08C0B0F8; loop 0x08C0E61C; beat loop 0x08C0A16C (the BEAT LOOP pad's own site,
pool 0x08C0F794, is not hooked: its position input is not decoded); REV 0x08C0F01C /
0x08C0F318). tw_qconv passes REV and any unknown caller to the stock convert
unchanged, so all can point at it.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONVERT = 0x08C1F6C2
POOLS = (0x08C0B0F8, 0x08C0E61C, 0x08C0A16C, 0x08C0F01C, 0x08C0F318)
MAGIC = 0x4B455754                     # "TWEK"


def syms():
    s = {}
    for ln in open(os.path.join(ROOT, "build/tweaks/tw.syms")):
        a, _, n = ln.split()
        s[n.lstrip("_")] = int(a, 16)
    return s


def blob():
    return open(os.path.join(ROOT, "build/tweaks/tw.bin"), "rb").read()


def install(mem, arm=True):
    """emulator install: code + zeroed bss, then the pool words"""
    s, b = syms(), blob()
    base = s["tw_head"]
    for a in range(base, s["end"], 4):
        v = mem.r32(a)
        assert v == 0 or mem.r32(base) == MAGIC, f"tweaks cave not empty at {a:#x}"
    for i, x in enumerate(b):
        mem.w8(base + i, x)
    for a in range((base + len(b) + 3) & ~3, s["end"], 4):
        mem.w32(a, 0)
    if arm:
        for p in POOLS:
            assert mem.r32(p) in (CONVERT, s["tw_qconv"]), f"pool {p:#x} = {mem.r32(p):#x}"
            mem.w32(p, s["tw_qconv"])
    return s
