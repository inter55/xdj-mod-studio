#!/bin/sh
# The big TOUCH FX + key shift engine: build/fxe/fxe.bin (chip memory
# 0xC1F40000) + stub.bin (0xC005F4C0) + the live installer cave ksh.bin that
# carries both (tools/keyshift_dsp/ksh.c -DTOP, same address 0x09800000).
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
C6=$ROOT/work/tic6x-tools/bin; SH=$ROOT/work/sh-tools/bin; OUT=${FXE_OUT:-$ROOT/build/fxe}
BASE=${KSH_BASE:-0x09800000}
mkdir -p "$OUT/inst"; cd "$ROOT/tools/fx_big"
CF="-march=c674x -mlittle-endian"
"$C6/tic6x-elf-gcc" -O2 $CF -msdata=none -ffreestanding -fno-builtin -nostdlib -Wall ${BURN:+-DBURN=${BURN}u} \
  -ffunction-sections -fno-strict-aliasing -fno-tree-loop-distribute-patterns -fno-thread-jumps -c fxe.c -o "$OUT/fxe.o"
"$C6/tic6x-elf-gcc" $CF -c ../fx_dsp/rts.S -o "$OUT/rts.o"
"$C6/tic6x-elf-ld" -T fxe.ld "$OUT/fxe.o" "$OUT/rts.o" -o "$OUT/fxe.elf"
"$C6/tic6x-elf-objcopy" -O binary "$OUT/fxe.elf" "$OUT/fxe.bin"
"$C6/tic6x-elf-nm" "$OUT/fxe.elf" > "$OUT/fxe.syms"
U=$("$C6/tic6x-elf-nm" -u "$OUT/fxe.elf"); [ -z "$U" ] || { echo "UNDEFINED: $U"; exit 1; }
T=$(awk '$3=="fxe_pull"{print "0x"$1}' "$OUT/fxe.syms"); T2=$(awk '$3=="fxe_rs"{print "0x"$1}' "$OUT/fxe.syms")
"$C6/tic6x-elf-gcc" $CF -DTARGET=$T -DTARGET2=$T2 -c stub.S -o "$OUT/stub.o"
"$C6/tic6x-elf-ld" -Ttext=0xC005F4C0 -e stub "$OUT/stub.o" -o "$OUT/stub.elf"
"$C6/tic6x-elf-objcopy" -O binary "$OUT/stub.elf" "$OUT/stub.bin"
N=$(wc -c < "$OUT/fxe.bin" | tr -d ' ')
[ "$N" -le 16384 ] || { echo "REFUSED: fxe.bin $N B > 16 KB"; exit 1; }
cp "$OUT/stub.bin" "$OUT/inst/ks.bin"; cp "$OUT/fxe.bin" "$OUT/inst/top.bin"
cd "$OUT/inst"
"$SH/sh-elf-gcc" -DPBUF=0xC1F44000 -DZSTATE=0x40 -DTOP=0xC1F40000 -DTOPSTATE=0xC1F44000 -DTOPZ=0x800 \
  -m4-nofpu -mdiv=call-div1 -ml -O2 -Wall -ffreestanding -fno-builtin \
  -ffunction-sections -fdata-sections -nostdlib -Wl,--gc-sections -Wl,-e,_ksh_entry \
  -Wl,--section-start=.entry=$BASE -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x40))) \
  -Wa,-I,"$OUT/inst" -o "$OUT/ksh.elf" "$ROOT/tools/keyshift_dsp/kshhook.S" "$ROOT/tools/keyshift_dsp/ksh.c" -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/ksh.elf" "$OUT/ksh.bin"
"$SH/sh-elf-nm" "$OUT/ksh.elf" | grep -E " _(ksh|ks_)" > "$OUT/ksh.syms"
# the same one-shot for flashed updates: it waits after power-on (ksh.c KSHBOOT)
"$SH/sh-elf-gcc" -DKSHBOOT=25000u -DPBUF=0xC1F44000 -DZSTATE=0x40 -DTOP=0xC1F40000 -DTOPSTATE=0xC1F44000 -DTOPZ=0x800 \
  -m4-nofpu -mdiv=call-div1 -ml -O2 -Wall -ffreestanding -fno-builtin \
  -ffunction-sections -fdata-sections -nostdlib -Wl,--gc-sections -Wl,-e,_ksh_entry \
  -Wl,--section-start=.entry=$BASE -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x40))) \
  -Wa,-I,"$OUT/inst" -o "$OUT/kshb.elf" "$ROOT/tools/keyshift_dsp/kshhook.S" "$ROOT/tools/keyshift_dsp/ksh.c" -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/kshb.elf" "$OUT/kshb.bin"
"$SH/sh-elf-nm" "$OUT/kshb.elf" | grep -E " _(ksh|ks_)" > "$OUT/kshb.syms"
F=$("$SH/sh-elf-objdump" -d "$OUT/ksh.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
[ "$F" = 0 ] || { echo "FPU instructions in the installer"; exit 1; }
"$ROOT/.venv/bin/python" - "$OUT" <<'P'
import sys
o = sys.argv[1]
s = {l.split()[2]: int(l.split()[0], 16) for l in open(o + "/ksh.syms")}
b = open(o + "/ksh.bin", "rb").read()
for a, z, f in (("_ks_dsp", "_ks_dsp_end", "stub.bin"), ("_ks_top", "_ks_top_end", "fxe.bin")):
    w = open(f"{o}/{f}", "rb").read(); q = s[a] - s["_ksh_entry"]
    assert b[q:q + len(w)] == w and s[z] - s[a] == len(w), f
print(f"fxe.bin {s['_ks_top_end'] - s['_ks_top']} B, stub {s['_ks_dsp_end'] - s['_ks_dsp']} B, cave {len(b)} B")
P
