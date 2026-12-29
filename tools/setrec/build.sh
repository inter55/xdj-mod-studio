#!/bin/sh
# Build the set recorder: build/setrec/sr.bin + sr.syms. After touchfx (tfx_fine).
# SR_BASE 0x098A6000 .. 0x098A8000: between the set helpers and SMART's energy table
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SH=$ROOT/work/sh-tools/bin
OUT=${SR_OUT:-$ROOT/build/setrec}
BASE=${SR_BASE:-0x098A6000}
mkdir -p "$OUT"; cd "$ROOT/tools/setrec"
D=$(cd "$ROOT" && "$ROOT/.venv/bin/python" -c "
import sys; sys.path[:0] = ['tools', '.']
import perform_pads as P
f = [int(l.split()[0], 16) for l in open('build/touchfx/tfx.syms') if l.split()[-1] == '_tfx_fine'][0]
print(f'-DPMASK={P.PMASK:#x}u -DRTKEY={P.RTKEY:#x}u -DTFXFINE={f:#x}u')")
"$SH/sh-elf-gcc" $D $SR_CFLAGS -m4-nofpu -mdiv=call-div1 -ml -Os -Wall -Wextra -ffreestanding -fno-builtin \
  -ffunction-sections -fdata-sections -nostdlib -Wl,--gc-sections -Wl,-e,_sr_touch_entry -Wl,-u,_sr_tick_entry \
  -Wl,--section-start=.entry=$BASE -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x80))) \
  -o "$OUT/sr.elf" srhook.S sr.c -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/sr.elf" "$OUT/sr.bin"
"$SH/sh-elf-nm" "$OUT/sr.elf" | grep -E " (_sr_|_end$|_rw$|_rr$|_lost$|_ring$)" > "$OUT/sr.syms"
N=$("$SH/sh-elf-objdump" -d "$OUT/sr.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
echo "FPU instructions: $N (must be 0)"; [ "$N" = 0 ]
END=$(awk '/ _end$/{print $1}' "$OUT/sr.syms")
[ $((0x$END)) -le $((0x098A8000)) ] || { echo "ERROR: end 0x$END past 0x098A8000" >&2; exit 1; }
cat "$OUT/sr.syms"; ls -l "$OUT/sr.bin"
