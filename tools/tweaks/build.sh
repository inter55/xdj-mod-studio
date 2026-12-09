#!/bin/sh
# Engine tweaks module: build/tweaks/tw.bin + tw.syms at TW_BASE
# (0x09728800, after the 1000MK2 font; part of the 96 KB at 0x09712000 that
# read zero on the deck idle/loaded/playing).
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SH=$ROOT/work/sh-tools/bin
OUT=$ROOT/build/tweaks
BASE=${TW_BASE:-0x09728800}
LIMIT=0x0972A000
mkdir -p "$OUT"
cd "$ROOT/tools/tweaks"
"$SH/sh-elf-gcc" -m4-nofpu -mdiv=call-div1 -ml -O2 -Wall -ffreestanding -fno-builtin \
  -ffunction-sections -fdata-sections -nostdlib -Wl,--gc-sections -Wl,-e,_tw_head \
  -Wl,--section-start=.entry=$BASE -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x40))) \
  -o "$OUT/tw.elf" twentry.S tw.c -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/tw.elf" "$OUT/tw.bin"
"$SH/sh-elf-nm" "$OUT/tw.elf" | grep -E " _(tw_|end$)" > "$OUT/tw.syms"
"$SH/sh-elf-size" "$OUT/tw.elf"
N=$("$SH/sh-elf-objdump" -d "$OUT/tw.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
echo "FPU instructions: $N (must be 0)"; [ "$N" = 0 ]
END=$("$SH/sh-elf-nm" "$OUT/tw.elf" | awk '$3=="_end"{print $1}')
[ $((0x$END)) -le $((LIMIT)) ] || { echo "ERROR: end 0x$END past $LIMIT"; exit 1; }
echo "end 0x$END"
cat "$OUT/tw.syms"
