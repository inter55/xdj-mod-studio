#!/bin/sh
# Build the track list's BPM + key: build/listinfo/li.bin + li.syms
# LI_BASE 0x09960000 (2026-12-29, was 0x09958000: the track filter grew): behind
# the instant doubles, below MY SET's rows (0x09966000, tools/trackfilter/myset.h);
# inside the band both decks read zero and the stick loader accepts.
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SH=$ROOT/work/sh-tools/bin
OUT=${LI_OUT:-$ROOT/build/listinfo}
BASE=${LI_BASE:-0x09960000}
mkdir -p "$OUT"; cd "$ROOT/tools/listinfo"
"$ROOT/.venv/bin/python" mkglyphs.py >/dev/null
D=$(cd "$ROOT" && "$ROOT/.venv/bin/python" -c "
import sys; sys.path[:0] = ['tools', '.']
import mysettings as M, perform_pads as P
print(f'-DMSOFF={M.MSOFF:#x}u -DRTKEY={P.RTKEY:#x}u -DMTW=0x0B6C4308u')")
T=$(awk '$3=="_tfs_mode"{print "-DTFS_MODE=0x"$1"u"} $3=="_tf_smart"{print "-DTF_SMART=0x"$1"u"} $3=="_set_n"{print "-DSET_N=0x"$1"u"}' "$ROOT/build/trackfilter/tf.syms" 2>/dev/null || true)
"$SH/sh-elf-gcc" $D $T $LI_CFLAGS -m4-nofpu -mdiv=call-div1 -ml -O2 -Wall -ffreestanding -fno-builtin \
  -fno-tree-loop-distribute-patterns -ffunction-sections -fdata-sections -nostdlib -Wl,--gc-sections -Wl,-e,_li_entry \
  -Wl,--section-start=.entry=$BASE -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x80))) \
  -o "$OUT/li.elf" lihook.S li.c -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/li.elf" "$OUT/li.bin"
"$SH/sh-elf-nm" "$OUT/li.elf" | grep -E " (_li_|_end$)" > "$OUT/li.syms"
N=$("$SH/sh-elf-objdump" -d "$OUT/li.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
echo "FPU instructions: $N (must be 0)"; [ "$N" = 0 ]
END=$(awk '/ _end$/{print $1}' "$OUT/li.syms")
[ $((0x$END)) -le $((0x09966000)) ] || { echo "ERROR: end 0x$END past 0x09966000" >&2; exit 1; }
cat "$OUT/li.syms"; ls -l "$OUT/li.bin"
