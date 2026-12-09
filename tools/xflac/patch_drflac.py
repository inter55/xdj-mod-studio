#!/usr/bin/env python3
"""patch_drflac.py OUT_DIR -- dr_flac.h with the SH-4 MAC prediction.

The pinned work/drflac/dr_flac.h stays untouched; this writes
OUT_DIR/dr_flac.h for the builds. 88 % of the deck's FLAC decode time was
drflac__decode_samples_with_residual__rice__scalar, mostly the LPC
prediction (16-bit files usually take dr_flac's 64-bit path:
bits + coefficient precision + log2(order) > 32). The SH-4's MAC unit does
one 32x32 -> 64 multiply-accumulate per `mac.l @Rm+,@Rn+`, so the patched
loop reverses the coefficients ONCE per subframe and runs the sum there.
Same integer maths as dr_flac (64-bit exact sum >> shift; the 32-bit path
is the low word, i.e. the sum mod 2^32), so the output is bit-identical:
tools/xflac_test.py compares deck build == native == ffmpeg.
Off the SH-4 (Mac oracle) the same reversed-coefficient path runs in plain
C, so the native build checks the reversal too.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FN = "static drflac_bool32 drflac__decode_samples_with_residual__rice__scalar(drflac_bs* bs,"
HELP = r'''
/* ---- XDJ-700 mod: SH-4 MAC-unit LPC prediction (tools/xflac/patch_drflac.py) ---- */
#if defined(__sh__) || defined(__SH4__)
/* needs SR.S = 0 (no saturation): the firmware never sets it (no `sets`).
   One out-of-line copy: gcc sizes an asm statement as ONE instruction, so
   ten inlined 32-long runs broke its branch-range estimates. */
static __attribute__((noinline)) drflac_uint64 xf_mac(drflac_uint32 order, const drflac_int32* crev, const drflac_int32* s)
{
    const drflac_int32* a = crev;
    const drflac_int32* b = s - order;
    drflac_uint32 n = order, hi, lo;
    /* unrolled: jump `order` mac.l from the end of a 32-long run (Duff) */
    __asm__ volatile ("clrmac\n"
                      "\tmov\t%2,r0\n"
                      "\tshll\tr0\n"
                      "\tneg\tr0,%2\n"
                      "\tmova\t2f,r0\n"
                      "\tadd\t%2,r0\n"
                      "\tjmp\t@r0\n"
                      "\tnop\n"
                      "\t.align 2\n"
                      "\t.rept 32\n"
                      "\tmac.l\t@%0+,@%1+\n"
                      "\t.endr\n"
                      "2:\tsts\tmach,%3\n"
                      "\tsts\tmacl,%4"
                      : "+r"(a), "+r"(b), "+r"(n), "=r"(hi), "=r"(lo)
                      : : "r0", "mach", "macl", "memory");
    return ((drflac_uint64)hi << 32) | lo;
}
#else
static DRFLAC_INLINE drflac_uint64 xf_mac(drflac_uint32 order, const drflac_int32* crev, const drflac_int32* s)
{
    drflac_int64 p = 0;
    const drflac_int32* b = s - order;
    drflac_uint32 i;
    for (i = 0; i < order; i++) p += (drflac_int64)crev[i] * b[i];
    return (drflac_uint64)p;
}
#endif
#define XF_P64(o, sh, c, s) ((drflac_int32)((drflac_int64)xf_mac((o), crev, (s)) >> (sh)))
#define XF_P32(o, sh, c, s) (((drflac_int32)(drflac_uint32)xf_mac((o), crev, (s))) >> (sh))
'''


def main():
    out = sys.argv[1]
    s = open(os.path.join(ROOT, "work/drflac/dr_flac.h")).read()
    a = s.index(FN)
    b = s.index("\n}\n", a) + 3
    body = s[a:b]
    n64 = body.count("drflac__calculate_prediction_64(lpcOrder, lpcShift, coefficients,")
    n32 = body.count("drflac__calculate_prediction_32(lpcOrder, lpcShift, coefficients,")
    assert (n64, n32) == (5, 5), (n64, n32)
    body = body.replace("drflac__calculate_prediction_64(lpcOrder, lpcShift, coefficients,",
                        "XF_P64(lpcOrder, lpcShift, coefficients,")
    body = body.replace("drflac__calculate_prediction_32(lpcOrder, lpcShift, coefficients,",
                        "XF_P32(lpcOrder, lpcShift, coefficients,")
    anchor = "    riceParamMask  = (drflac_uint32)~((~0UL) << riceParam);\n"
    assert body.count(anchor) == 1
    body = body.replace(anchor, anchor +
                        "    drflac_int32 crev[32];\n"
                        "    for (i = 0; i < lpcOrder; i++) crev[i] = coefficients[lpcOrder - 1 - i];\n")
    assert "drflac_int32 crev[32]" in body
    s = s[:a] + HELP + body + s[b:]
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, "dr_flac.h"), "w").write(s)
    print(f"patched dr_flac.h -> {out} (5 + 5 prediction sites)")


if __name__ == "__main__":
    main()
