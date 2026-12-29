#!/bin/sh
# Build the view engine: build/viewengine/ve.bin + ve.syms
# VE_BASE 0x09A00000: free in the emulator in every state checked; NOT
# deck-surveyed yet (docs/VIEW_ENGINE.md M4). Code limit VE_BASE+0xBFF0,
# its variables at +0xC000..+0xCFC0; designs: main at VE_BASE+0xD000, PERFORM at 0x09AE0000.
# 2026-12-28: COLD functions live in a second piece, ve2.bin at 0x099F8000
# (32 KB under the engine; FLAC+Opus ends below it, tools/xflac/build_vfile.sh).
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SH=$ROOT/work/sh-tools/bin
OUT=${VE_OUT:-$ROOT/build/viewengine}
BASE=${VE_BASE:-0x09A00000}
C2=0x099F8000
mkdir -p "$OUT"
# where the PERFORM mods keep their state (tabs, pages, stems, key, record mode)
PVD=$(cd "$ROOT" && python3 tools/viewengine/addrs.py 2>/dev/null || "$ROOT/.venv/bin/python" "$ROOT/tools/viewengine/addrs.py")
[ -n "$PVD" ] || { echo "ERROR: addrs.py" >&2; exit 1; }
cd "$ROOT/tools/viewengine"
"$SH/sh-elf-gcc" $VE_CFLAGS $PVD -m4-nofpu -mdiv=call-div1 -ml -O2 -Wall -ffreestanding -fno-builtin \
  -ffunction-sections -fdata-sections -nostdlib -Wl,--gc-sections -Wl,-e,_ve_head \
  -Wl,--section-start=.entry=$BASE -Wl,--section-start=.c2=$C2 -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x200))) \
 -Wl,-Tbss=$(printf '0x%X' $((BASE + 0xC000))) \
  -o "$OUT/ve.elf" vehook.S ve.c -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/ve.elf" "$OUT/ve.bin"
"$SH/sh-elf-objcopy" -O binary -j .c2 "$OUT/ve.elf" "$OUT/ve2.bin"
"$SH/sh-elf-nm" "$OUT/ve.elf" | grep -E " (_ve_|_end$)" > "$OUT/ve.syms"
N=$("$SH/sh-elf-objdump" -d "$OUT/ve.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
echo "FPU instructions: $N (must be 0)"; [ "$N" = 0 ]
END=$(awk '/ _end$/{print $1}' "$OUT/ve.syms")
LIM=$(printf "0x%X" $((BASE + 0xCFC0)))
[ $(stat -f %z "$OUT/ve.bin" 2>/dev/null || stat -c %s "$OUT/ve.bin") -le $((0xBFF0)) ] || { echo "ERROR: code too big" >&2; exit 1; }
[ $((0x$END)) -le $((LIM)) ] || { echo "ERROR: end 0x$END past $LIM" >&2; exit 1; }
N2=$(stat -f %z "$OUT/ve2.bin" 2>/dev/null || stat -c %s "$OUT/ve2.bin")
[ $N2 -gt 0 ] && [ $N2 -le 32768 ] || { echo "ERROR: ve2.bin $N2 B" >&2; exit 1; }
cat "$OUT/ve.syms"; ls -l "$OUT/ve.bin" "$OUT/ve2.bin"
