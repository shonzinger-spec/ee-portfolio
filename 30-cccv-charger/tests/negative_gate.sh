#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/cccv_charger" "$root/tests" "$tmp/"
python3 - "$tmp/cccv_charger/simulation.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
target='current_command = min(max(current_raw, 0.0), config.current_limit_a)'
if s.count(target) != 1: raise SystemExit('current clamp mutation target changed')
p.write_text(s.replace(target,'current_command = current_raw'))
PY
set +e
(cd "$tmp" && PYTHONPATH="$tmp" python3 -m pytest -q tests/test_simulation.py -k charge_transitions) >"$tmp/mutant.log" 2>&1
status=$?
set -e
if [ "$status" -eq 0 ] || ! grep -F 'failed' "$tmp/mutant.log" >/dev/null; then
    cat "$tmp/mutant.log"
    echo 'FAIL: current-limit tests did not reject the unclamped actuator mutant'
    exit 1
fi
echo 'PASS: charge-control limit test rejected the unclamped actuator mutant'
