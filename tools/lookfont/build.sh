#!/bin/sh
# the look's font in the deck's lists: build/lookfont/lf.bin @0x09A2C000
# (inside the view engine's own memory), letters at 0x09A2D000
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd); SH=$ROOT/work/sh-tools/bin; OUT=${LF_OUT:-$ROOT/build/lookfont}
BASE=0x09A2C000; mkdir -p "$OUT"; cd "$ROOT/tools/lookfont"
"$SH/sh-elf-gcc" $LF_CFLAGS -DLF_DATA=0x09A2D000u -m4-nofpu -mdiv=call-div1 -ml -O2 -Wall -ffreestanding -fno-builtin -nostdlib \
  -Wl,-e,_lf_head -Wl,--section-start=.entry=$BASE -Wl,-Ttext=0x09A2C010 -o "$OUT/lf.elf" lfentry.S lf.c -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/lf.elf" "$OUT/lf.bin"
"$SH/sh-elf-nm" "$OUT/lf.elf" | grep -E " (_lf_|_end$)" > "$OUT/lf.syms"
END=$(awk '/ _end$/{print $1}' "$OUT/lf.syms")
[ $((0x$END)) -le $((0x09A2CFC0)) ] || { echo "ERROR: lf too big 0x$END" >&2; exit 1; }
N=$("$SH/sh-elf-objdump" -d "$OUT/lf.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
[ "$N" = 0 ] || { echo "ERROR: FPU code" >&2; exit 1; }
cat "$OUT/lf.syms"; ls -l "$OUT/lf.bin"
