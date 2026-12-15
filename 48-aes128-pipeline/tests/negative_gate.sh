#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/rtl" "$root/tb" "$tmp/"
python3 - "$tmp/rtl/aes_sbox.v" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
target="8'h40: out_byte=8'h09;"
if s.count(target) != 1: raise SystemExit('S-box mutation target changed')
p.write_text(s.replace(target,"8'h40: out_byte=8'h00;"))
PY
set +e
iverilog -g2012 -Wall -s tb_aes128_pipeline -o "$tmp/aes.vvp" "$tmp"/rtl/*.v "$tmp/tb/tb_aes128_pipeline.v" >"$tmp/mutant.log" 2>&1 && vvp "$tmp/aes.vvp" >>"$tmp/mutant.log" 2>&1
status=$?
set -e
if [ "$status" -eq 0 ] || ! grep -F 'mismatch' "$tmp/mutant.log" >/dev/null; then
    cat "$tmp/mutant.log"; echo 'FAIL: NIST vectors did not reject the S-box mutant'; exit 1
fi
echo 'PASS: NIST vectors rejected the corrupted S-box mutant'
