#!/bin/sh
# Build VIEW TEST 1: build/viewtest/vt.bin + vt.syms
# VT_BASE 0x097C0000 (inside 0x097A0000..0x09800000: the permanent UPD's
# key-shift DSP copy -- free on a cable (RAM) install, NOT for permanent
# builds). Limit 0x097C8000. Deck use needs the read-only survey first.
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SH=$ROOT/work/sh-tools/bin
OUT=${VT_OUT:-$ROOT/build/viewtest}
BASE=${VT_BASE:-0x097C0000}
mkdir -p "$OUT"
cd "$ROOT/tools/viewtest"
"$ROOT/.venv/bin/python" mkglyphs.py >/dev/null
"$SH/sh-elf-gcc" -m4-nofpu -mdiv=call-div1 -ml -O2 -Wall -ffreestanding -fno-builtin \
  -ffunction-sections -fdata-sections -nostdlib -Wl,--gc-sections -Wl,-e,_vt_entry \
  -Wl,--section-start=.entry=$BASE -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x40))) \
  -o "$OUT/vt.elf" vthook.S vt.c -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/vt.elf" "$OUT/vt.bin"
"$SH/sh-elf-nm" "$OUT/vt.elf" | grep -E " (_vt_|_end$)" > "$OUT/vt.syms"
N=$("$SH/sh-elf-objdump" -d "$OUT/vt.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
echo "FPU instructions: $N (must be 0)"; [ "$N" = 0 ]
END=$(awk '/ _end$/{print $1}' "$OUT/vt.syms")
[ $((0x$END)) -le $((0x097C8000)) ] || { echo "ERROR: end 0x$END past 0x097C8000" >&2; exit 1; }
cat "$OUT/vt.syms"; ls -l "$OUT/vt.bin"
