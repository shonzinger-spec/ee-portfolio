#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/rtl" "$root/tb" "$tmp/"
python3 - "$tmp/rtl/hazard_unit.v" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
target="if (exmem_reg_write && exmem_rd != 0 && exmem_rd == idex_rs1) forward_a = 2'b10;"
if s.count(target) != 1: raise SystemExit('EX forwarding mutation target changed')
p.write_text(s.replace(target, target.replace("2'b10", "2'b00")))
PY
set +e
iverilog -g2012 -Wall -s tb_risc8 -o "$tmp/risc8.vvp" "$tmp"/rtl/*.v "$tmp/tb/tb_risc8.v" >"$tmp/mutant.log" 2>&1 && vvp "$tmp/risc8.vvp" >>"$tmp/mutant.log" 2>&1
status=$?
set -e
if [ "$status" -eq 0 ] || ! grep -F 'failed:' "$tmp/mutant.log" >/dev/null; then
    cat "$tmp/mutant.log"; echo 'FAIL: CPU test did not reject the forwarding mutant'; exit 1
fi
echo 'PASS: dependent-instruction test rejected the disabled EX-forwarding mutant'
