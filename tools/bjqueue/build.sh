#!/bin/sh
# Beat-jump retry module (GitHub #20): build/bjqueue/bj.bin + bj.syms.
# BJ_BASE default 0x09792700: the gap after the light-mode text module
# (ends 0x0979266C) and before the hot cue swipe module (0x09793000), inside
# the USB-MTP heap that the PERFORM mods already live in (free unless a phone
# is plugged in; installers survey it first).
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SH=$ROOT/work/sh-tools/bin
OUT=${BJ_OUT:-$ROOT/build/bjqueue}
case "$OUT" in /*) ;; *) OUT=$ROOT/$OUT ;; esac
BASE=${BJ_BASE:-0x09792700}
LIMIT=0x09793000
mkdir -p "$OUT"
cd "$ROOT/tools/bjqueue"
DEFS=$("$ROOT/.venv/bin/python" -c "
import sys; sys.path[:0]=['$ROOT','$ROOT/tools']
import perform_pads as P
assert len({w for _, w in P.ITEMS}) == 1
print(f'-DITEMX={\",\".join(str(x) for x, _ in P.ITEMS)} -DPADW={P.ITEMS[0][1]} -DHCY={P.HC_Y} -DHCH={P.HC_H} -DMSOFF={P.MSOFF:#x}u -DPST={P.PST:#x}u -DPAYDOWN={P.PAYDOWN:#x}u')")
"$SH/sh-elf-gcc" -m4-nofpu -mdiv=call-div1 -ml -Os -Wall -ffreestanding -fno-builtin \
  -ffunction-sections -fdata-sections -nostdlib -Wl,--gc-sections -Wl,-e,_bj_entry \
  $DEFS $BJ_CFLAGS \
  -Wl,--section-start=.entry=$BASE -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x80))) \
  -o "$OUT/bj.elf" bjhook.S bj.c -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/bj.elf" "$OUT/bj.bin"
"$SH/sh-elf-nm" "$OUT/bj.elf" | grep -E " (_bj_|_end$)" > "$OUT/bj.syms"
N=$("$SH/sh-elf-objdump" -d "$OUT/bj.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
echo "FPU instructions: $N (must be 0)"; [ "$N" = 0 ]
END=$(awk '/ _end$/{print $1}' "$OUT/bj.syms")
[ $((0x$END)) -le $((LIMIT)) ] || { echo "ERROR: end 0x$END past $LIMIT" >&2; exit 1; }
cat "$OUT/bj.syms"; ls -l "$OUT/bj.bin"
