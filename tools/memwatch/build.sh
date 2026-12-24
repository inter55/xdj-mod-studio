#!/bin/sh
# READ-ONLY chip memory watch: build/memwatch/mw.bin at MW_BASE
# (default 0x09800000 = the key-shift one-shot area, deck-surveyed).
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SH=$ROOT/work/sh-tools/bin
OUT=$ROOT/build/memwatch
BASE=${MW_BASE:-0x09800000}
mkdir -p "$OUT"; cd "$ROOT/tools/memwatch"
"$SH/sh-elf-gcc" -m4-nofpu -mdiv=call-div1 -ml -O2 -Wall -ffreestanding -fno-builtin \
  -ffunction-sections -fdata-sections -nostdlib -Wl,--gc-sections -Wl,-e,_mw_entry \
  -Wl,--section-start=.entry=$BASE -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x40))) \
  -o "$OUT/mw.elf" mwhook.S mw.c -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/mw.elf" "$OUT/mw.bin"
"$SH/sh-elf-nm" "$OUT/mw.elf" | grep -E " (_mw_|_end$)" > "$OUT/mw.syms"
N=$("$SH/sh-elf-objdump" -d "$OUT/mw.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
echo "FPU instructions: $N (must be 0)"; [ "$N" = 0 ]
cat "$OUT/mw.syms"; ls -l "$OUT/mw.bin"
