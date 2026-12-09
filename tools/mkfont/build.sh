#!/bin/sh
# XDJ-1000MK2 system font module: build/mkfont/mf.bin + mf.syms at MF_BASE
# (0x09712000: 96 KB that read zero on the deck idle/loaded/playing --
# ~/.xdj700_memstates.json; LINK states still to survey). The font data and
# tables are bss: tools/mkfont.py writes them from the user's own 1000MK2
# image at install time (never shipped).
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SH=$ROOT/work/sh-tools/bin
OUT=$ROOT/build/mkfont
BASE=${MF_BASE:-0x09712000}
LIMIT=0x09728800              # tweaks module from here
mkdir -p "$OUT"
cd "$ROOT/tools/mkfont"
"$SH/sh-elf-gcc" -m4-nofpu -mdiv=call-div1 -ml -O2 -Wall -ffreestanding -fno-builtin \
  -ffunction-sections -fdata-sections -nostdlib -Wl,--gc-sections -Wl,-e,_mf_head \
  -Wl,--section-start=.entry=$BASE -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x40))) \
  -o "$OUT/mf.elf" mfentry.S mf.c -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/mf.elf" "$OUT/mf.bin"
"$SH/sh-elf-nm" "$OUT/mf.elf" | grep -E " _(mf_|end$)" > "$OUT/mf.syms"
"$SH/sh-elf-size" "$OUT/mf.elf"
N=$("$SH/sh-elf-objdump" -d "$OUT/mf.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
echo "FPU instructions: $N (must be 0)"; [ "$N" = 0 ]
END=$("$SH/sh-elf-nm" "$OUT/mf.elf" | awk '$3=="_end"{print $1}')
[ $((0x$END)) -le $((LIMIT)) ] || { echo "ERROR: end 0x$END past $LIMIT"; exit 1; }
echo "end 0x$END"
cat "$OUT/mf.syms"
