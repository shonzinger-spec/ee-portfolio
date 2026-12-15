#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/rf_smith" "$root/tests" "$tmp/"
python3 - "$tmp/rf_smith/design.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); s=p.read_text()
target='"final_ohm": [z_final.real, z_final.imag]'
if s.count(target) != 2: raise SystemExit('final impedance mutation target changed')
p.write_text(s.replace(target, '"final_ohm": [z_final.real + 1.0, z_final.imag]'))
PY
set +e
(cd "$tmp" && PYTHONPATH="$tmp" python3 -m pytest -q tests/test_design.py -k match_solutions) >"$tmp/mutant.log" 2>&1
status=$?
set -e
if [ "$status" -eq 0 ] || ! grep -F 'failed' "$tmp/mutant.log" >/dev/null; then
    cat "$tmp/mutant.log"
    echo 'FAIL: exact-match acceptance test did not reject the corrupted result'
    exit 1
fi
echo 'PASS: exact-match tests rejected the corrupted final-impedance mutant'
