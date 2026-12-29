#!/bin/sh
# Build the TOUCH FX panel cave: build/touchfx/tfx.bin + tfx.syms
# TFX_BASE default 0x09844000 (after the stems module, inside the
# all-states-zero band 0x09836000..0x0996D000, CLAUDE.md sec. 77; still
# needs a read-only deck survey before a deck install). Must end
# before 0x0984B000 (stems read batch at 0x0984B400, theme map at 0x09850000).
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SH=$ROOT/work/sh-tools/bin
OUT=$ROOT/build/touchfx
BASE=${TFX_BASE:-0x09844000}
mkdir -p "$OUT"
cd "$ROOT/tools/touchfx"
"$ROOT/.venv/bin/python" mkglyphs.py >/dev/null
eval $(cd "$ROOT" && "$ROOT/.venv/bin/python" -c "
import sys; sys.path[:0] = ['tools', '.']
import perform_pads as PP
import vredirect as VR
L, R = PP.KSL, PP.KSR
M = PP.KSM
print('KSF=\"-DKSM_X=%d -DKSM_Y=%d -DKSM_W=%d -DKSTAB_Y=%d -DC_KSL=%#x -DC_KSD=%#x -DC_KSS=%#x -DC_KSF=%#x\"' % (M[0], M[1], M[2], PP.TAB_Y[2], PP.KS_LIGHT, PP.KS_DARK, PP.KS_STRIP, PP.KS_FILL))
print('PST=%#x MSOFF=%#x VRVTBL=%#x KSD=\"-DKS_Y0=%du -DKS_Y1=%du -DKSL_X0=%du -DKSL_X1=%du -DKSR_X0=%du -DKSR_X1=%du\"' % (PP.PST, PP.MSOFF, VR.VTBL, L[1], L[1] + L[3], L[0], L[0] + L[2], R[0], R[0] + R[2]))")
# FX_ROLL=1 / FX_REVERB=1: the panel must match the DSP engine it is installed
# with, or the grid offers an effect the blob does not implement.
EXTRA=""
[ -n "$FX_ROLL" ] && EXTRA="$EXTRA -DFX_ROLL=1"
[ -n "$FX_REVERB" ] && EXTRA="$EXTRA -DFX_REVERB=1"
[ -n "$FX_PITCH" ] && EXTRA="$EXTRA -DFX_PITCH=1"
# 1.4: the panel writes the combined key + effect word (engine FX_KEY=1,
# tools/fx_dsp/build_fxh.sh default). FX_KEY=0 = the old effect-only word.
[ "${FX_KEY:-1}" != 0 ] && EXTRA="$EXTRA -DFX_KEY=1"
[ -n "$REDRAW_MS" ] && EXTRA="$EXTRA -DREDRAW_MS=${REDRAW_MS}u"   # tests: 0 = no repaint limit
# LIGHT theme: flip the panel's neutral colours while the light add-on is on
LTA=$(awk '$3=="_lt_active"{print "0x"$1}' "$ROOT/build/lighttext/lt.syms" 2>/dev/null)
[ -n "$LTA" ] && EXTRA="$EXTRA -DLT_ACTIVE=${LTA}u"
#   # engine: FX_PITCH=1 FX_NO_RING=1
# BUILD UP (bu.c) is a piece of its own: everything in it, data and variables too,
# goes into .c2 at BU_BASE (behind the instant doubles, below 0x09960000).
BUB=${BU_BASE:-0x0995E000}
CF="-m4-nofpu -mdiv=call-div1 -ml -Wall -ffreestanding -fno-builtin -nostdlib"
"$SH/sh-elf-gcc" $CF -Os -fno-common -fno-zero-initialized-in-bss -c bu.c -o "$OUT/bu.o"
PSB=${PS_BASE:-0x098A2000}      # the preset row (ps.c): behind the centre colours (they end 0x098A0D5C)
"$SH/sh-elf-gcc" $CF -Os -fno-common -fno-zero-initialized-in-bss -c ps.c -o "$OUT/ps.o"
RN=$("$SH/sh-elf-objdump" -h "$OUT/ps.o" | awk '$2 ~ /^\.(text|rodata|data)/ {printf " --rename-section %s=.c3,alloc,load,contents,code", $2}')
"$SH/sh-elf-objcopy" $RN "$OUT/ps.o" "$OUT/ps2.o"
RN=$("$SH/sh-elf-objdump" -h "$OUT/bu.o" | awk '$2 ~ /^\.(text|rodata|data)/ {printf " --rename-section %s=.c2,alloc,load,contents,code", $2}')
"$SH/sh-elf-objcopy" $RN "$OUT/bu.o" "$OUT/bu2.o"
"$SH/sh-elf-gcc" -DPST=${PST}u -DMSOFF=${MSOFF}u -DVRVTBL=${VRVTBL}u -DBU_HEAD=${BUB}u -DPS_HEAD=${PSB}u $KSD $KSF $EXTRA $CF -O2 \
  -ffunction-sections -fdata-sections -Wl,--gc-sections \
  -Wl,-u,_bu_head -Wl,-u,_ps_head -Wl,--section-start=.c3=$PSB -Wl,-e,_tfx_flush_entry -Wl,--section-start=.entry=$BASE -Wl,--section-start=.c2=$BUB \
  -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x80))) \
  -o "$OUT/tfx.elf" tfxhook.S tfx.c buhead.S "$OUT/bu2.o" pshead.S "$OUT/ps2.o" -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/tfx.elf" "$OUT/tfx.bin"
"$SH/sh-elf-objcopy" -O binary -j .c2 "$OUT/tfx.elf" "$OUT/bu.bin"
"$SH/sh-elf-objcopy" -O binary -j .c3 "$OUT/tfx.elf" "$OUT/ps.bin"
N3=$(stat -f %z "$OUT/ps.bin" 2>/dev/null || stat -c %s "$OUT/ps.bin")
[ $N3 -gt 0 ] && [ $((PSB + N3)) -le $((0x098A4000)) ] || { echo "preset row too big: $N3 B"; exit 1; }
N2=$(stat -f %z "$OUT/bu.bin" 2>/dev/null || stat -c %s "$OUT/bu.bin")
[ $N2 -gt 0 ] && [ $((BUB + N2)) -le $((0x09960000)) ] || { echo "BUILD UP too big: $N2 B"; exit 1; }
echo "BUILD UP $BUB $N2 B, preset row $PSB $N3 B"
"$SH/sh-elf-nm" "$OUT/tfx.elf" | grep -E " _tfx_| _bu_| _ps_|_end$" > "$OUT/tfx.syms"
"$SH/sh-elf-size" "$OUT/tfx.elf"
END=$(awk '$3=="_end"{print "0x"$1}' "$OUT/tfx.syms")
[ $((END)) -le $((0x0984B000)) ] || { echo "cave too big: ends $END"; exit 1; }
N=$("$SH/sh-elf-objdump" -d "$OUT/tfx.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
echo "FPU instructions: $N (must be 0)"; [ "$N" = 0 ]
echo "end $END"; ls -l "$OUT/tfx.bin"
grep -qi "$(printf '%08x' $((BUB))) . _bu_head" "$OUT/tfx.syms" || { echo "BUILD UP's head word is not first"; exit 1; }
grep -qi "$(printf '%08x' $((PSB))) . _ps_head" "$OUT/tfx.syms" || { echo "the preset row's head word is not first"; exit 1; }
