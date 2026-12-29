#!/bin/sh
# Build the title-bar key module: build/titlekey/tk.bin + tk.syms
# TK_BASE default 0x0976F000: the 4 KB between the waveform snapshot slots
# (end 0x0976F000) and the themes (0x09770000), zero on the deck in every
# state. 1.4 used 0x09728C00 = the firmware's USB folder cache
# (0x09709800..0x09729800): cleared on every stick insert -> deck froze.
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SH=$ROOT/work/sh-tools/bin
OUT=${TK_OUT:-$ROOT/build/titlekey}
BASE=${TK_BASE:-0x0976F000}
mkdir -p "$OUT"
cd "$ROOT/tools/titlekey"
"$ROOT/.venv/bin/python" mkglyphs.py >/dev/null
TF=$(awk '$3=="_tfx_fine"{print "-DTFX_FINE=0x"$1"u"}' "$ROOT/build/touchfx/tfx.syms" 2>/dev/null || true)   # cents of the key (build touchfx first)
"$SH/sh-elf-gcc" $TF -m4-nofpu -mdiv=call-div1 -ml -Os -Wall -ffreestanding -fno-builtin \
  -ffunction-sections -fdata-sections -nostdlib -Wl,--gc-sections -Wl,-e,_tk_entry \
  -Wl,--section-start=.entry=$BASE -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x80))) \
  -o "$OUT/tk.elf" tkhook.S tk.c -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/tk.elf" "$OUT/tk.bin"
"$SH/sh-elf-nm" "$OUT/tk.elf" | grep -E " (_tk_|_end$)" > "$OUT/tk.syms"
N=$("$SH/sh-elf-objdump" -d "$OUT/tk.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
echo "FPU instructions: $N (must be 0)"; [ "$N" = 0 ]
END=$(awk '/ _end$/{print $1}' "$OUT/tk.syms")
[ $((0x$END)) -le $((0x0976FC00)) ] || { echo "ERROR: end 0x$END past 0x0976FC00" >&2; exit 1; }
cat "$OUT/tk.syms"; ls -l "$OUT/tk.bin"
