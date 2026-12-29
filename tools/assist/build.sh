#!/bin/sh
# Build the set helpers: build/assist/as.bin + as.syms
# AS_BASE 0x098A4000 (2026-12-30; before 0x0996E000, close behind the cover decoder's
# colour buffer): behind the centre colours and the preset row, below the energy table
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SH=$ROOT/work/sh-tools/bin
OUT=${AS_OUT:-$ROOT/build/assist}
BASE=${AS_BASE:-0x098A4000}
mkdir -p "$OUT"; cd "$ROOT/tools/assist"
"$ROOT/.venv/bin/python" mkglyphs.py >/dev/null
D=$(cd "$ROOT" && "$ROOT/.venv/bin/python" -c "
import sys; sys.path[:0] = ['tools', '.']
import mysettings as M
print(f'-DMSOFF={M.MSOFF:#x}u')")
"$SH/sh-elf-gcc" $D $AS_CFLAGS -m4-nofpu -mdiv=call-div1 -ml -Os -Wall -ffreestanding -fno-builtin \
  -ffunction-sections -fdata-sections -nostdlib -Wl,--gc-sections -Wl,-e,_as_entry \
  -Wl,--section-start=.entry=$BASE -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x80))) \
  -o "$OUT/as.elf" ashook.S as.c -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/as.elf" "$OUT/as.bin"
"$SH/sh-elf-nm" "$OUT/as.elf" | grep -E " (_as_|_end$|_want$|_hold$)" > "$OUT/as.syms"
N=$("$SH/sh-elf-objdump" -d "$OUT/as.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
echo "FPU instructions: $N (must be 0)"; [ "$N" = 0 ]
END=$(awk '/ _end$/{print $1}' "$OUT/as.syms")
[ $((0x$END)) -le $((0x098A6000)) ] || { echo "ERROR: end 0x$END past 0x098A6000" >&2; exit 1; }
cat "$OUT/as.syms"; ls -l "$OUT/as.bin"
