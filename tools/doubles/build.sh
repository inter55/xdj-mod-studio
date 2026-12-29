#!/bin/sh
# Build instant doubles: build/doubles/db.bin + db.syms
# DB_BASE 0x0995C000: behind the track list module (tools/listinfo, ends below
# it), inside the band both decks read zero and the stick loader accepts.
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SH=$ROOT/work/sh-tools/bin
OUT=${DB_OUT:-$ROOT/build/doubles}
BASE=${DB_BASE:-0x0995C000}
mkdir -p "$OUT"; cd "$ROOT/tools/doubles"
"$ROOT/.venv/bin/python" mkglyphs.py >/dev/null
D=$(cd "$ROOT" && "$ROOT/.venv/bin/python" -c "
import sys; sys.path[:0] = ['tools', '.']
import mysettings as M
print(f'-DMSOFF={M.MSOFF:#x}u')")
"$SH/sh-elf-gcc" $D $DB_CFLAGS -m4-nofpu -mdiv=call-div1 -ml -Os -Wall -ffreestanding -fno-builtin \
  -ffunction-sections -fdata-sections -nostdlib -Wl,--gc-sections -Wl,-e,_db_entry \
  -Wl,--section-start=.entry=$BASE -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x80))) \
  -o "$OUT/db.elf" dbhook.S db.c -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/db.elf" "$OUT/db.bin"
"$SH/sh-elf-nm" "$OUT/db.elf" | grep -E " (_db_|_end$|_pm_peer$|_cue_ms$|_lead$|_lat_n$)" > "$OUT/db.syms"
N=$("$SH/sh-elf-objdump" -d "$OUT/db.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
echo "FPU instructions: $N (must be 0)"; [ "$N" = 0 ]
END=$(awk '/ _end$/{print $1}' "$OUT/db.syms")
[ $((0x$END)) -le $((0x09960000)) ] || { echo "ERROR: end 0x$END past 0x09960000" >&2; exit 1; }
cat "$OUT/db.syms"; ls -l "$OUT/db.bin"
