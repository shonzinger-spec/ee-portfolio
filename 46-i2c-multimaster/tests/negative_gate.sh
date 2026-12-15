#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/rtl" "$root/tb" "$tmp/"
python3 - "$tmp/rtl/i2c_master_tx.v" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
target='if (shift_reg[7] && !sda) begin'
if s.count(target) != 1: raise SystemExit('arbitration comparator mutation target changed')
p.write_text(s.replace(target,'if (shift_reg[7] && sda) begin'))
PY
set +e
iverilog -g2012 -Wall -s tb_i2c_master_tx -o "$tmp/i2c.vvp" "$tmp"/rtl/*.v "$tmp/tb/tb_i2c_master_tx.v" >"$tmp/mutant.log" 2>&1 && vvp "$tmp/i2c.vvp" >>"$tmp/mutant.log" 2>&1
status=$?
set -e
if [ "$status" -eq 0 ] || ! grep -F 'FATAL:' "$tmp/mutant.log" >/dev/null; then
    cat "$tmp/mutant.log"; echo 'FAIL: arbitration test did not reject the comparator mutant'; exit 1
fi
echo 'PASS: two-master test rejected the inverted arbitration comparator mutant'
