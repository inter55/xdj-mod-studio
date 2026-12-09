#!/bin/sh
# Build the view-screen module: build/viewshot/vs.bin + vs.syms
# VIEW=1500x|3000 (default 1500x), THEME=stock|<theme>, TRACK=<ANLZ dir>.
# VS_BASE default 0x09960000, the surveyed all-states-zero hole between the
# track filter (ends 0x09960000) and FLAC/Opus (0x09970000); limit 0x0996D000.
# Deck use needs a read-only survey first (tools/viewshot_apply.py --survey).
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SH=$ROOT/work/sh-tools/bin
OUT=${VS_OUT:-$ROOT/build/viewshot}
BASE=${VS_BASE:-0x09960000}
VIEW=${VIEW:-1500x}
THEME=${THEME:-stock}
mkdir -p "$OUT"
cd "$ROOT/tools/viewshot"
"$ROOT/.venv/bin/python" mkscreen.py --view "$VIEW" --theme "$THEME" \
  ${TRACK:+--track "$TRACK"} --out "$OUT"
"$SH/sh-elf-gcc" -m4-nofpu -mdiv=call-div1 -ml -Os -Wall -ffreestanding \
  -fno-builtin -ffunction-sections -fdata-sections -nostdlib \
  -Wl,--gc-sections -Wl,-e,_vs_entry \
  -Wl,--section-start=.entry=$BASE -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x40))) \
  -o "$OUT/vs.elf" vshook.S vs.c "$OUT/vs_image.S" -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data \
  "$OUT/vs.elf" "$OUT/vs.bin"
"$SH/sh-elf-nm" "$OUT/vs.elf" | grep -E " (_vs_|_end$)" > "$OUT/vs.syms"
cp "$OUT/vs.bin" "$OUT/vs_$VIEW.bin"
cp "$OUT/vs.elf" "$OUT/vs_$VIEW.elf"
cp "$OUT/vs.syms" "$OUT/vs_$VIEW.syms"
cp "$OUT/meta.json" "$OUT/meta_$VIEW.json"
cp "$OUT/preview.png" "$OUT/preview_$VIEW.png"
N=$("$SH/sh-elf-objdump" -d "$OUT/vs.elf" | awk -F'\t' 'NF>=3{print $3}' \
  | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
echo "FPU instructions: $N (must be 0)"; [ "$N" = 0 ]
END=$(awk '/ _end$/{print $1}' "$OUT/vs.syms")
[ $((0x$END)) -le $((0x0996D000)) ] || {
  echo "ERROR: end 0x$END past 0x0996D000" >&2; exit 1; }
cat "$OUT/vs.syms"; ls -l "$OUT/vs.bin"
