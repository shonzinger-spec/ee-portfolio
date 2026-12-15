#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/rtl" "$root/tb" "$tmp/"
python3 - "$tmp/rtl/cordic16.v" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
target='wire sin_negative = quadrant[1];'
if s.count(target) != 1: raise SystemExit('quadrant-sign mutation target changed')
p.write_text(s.replace(target, "wire sin_negative = 1'b0;"))
PY
set +e
iverilog -g2012 -Wall -s tb_cordic16 -o "$tmp/cordic.vvp" "$tmp"/rtl/*.v "$tmp/tb/tb_cordic16.v" >"$tmp/mutant.log" 2>&1 && vvp "$tmp/cordic.vvp" >>"$tmp/mutant.log" 2>&1
status=$?
set -e
if [ "$status" -eq 0 ] || ! grep -F 'sine error' "$tmp/mutant.log" >/dev/null; then
    cat "$tmp/mutant.log"; echo 'FAIL: angle test did not reject the quadrant-sign mutant'; exit 1
fi
echo 'PASS: quadrant test rejected the inverted sine-sign mutant'
