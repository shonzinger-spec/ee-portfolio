#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp -R "$root/sis" "$tmp/sis"
cp "$root/tests/test_logic.py" "$tmp/test_logic.py"
python - "$tmp/sis/logic.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); text=p.read_text()
old='pa>=self.config.trip_pressure_bar'
new='pa<=self.config.trip_pressure_bar'
if old not in text: raise SystemExit('could not locate channel A high-trip comparator')
p.write_text(text.replace(old,new,1))
PY
set +e
(cd "$tmp" && PYTHONPATH="$tmp" pytest -q test_logic.py -k '1oo2 or scenarios') >"$tmp/mutant.log" 2>&1
status=$?
set -e
cat "$tmp/mutant.log"
if [ "$status" -eq 0 ]; then echo "FAIL: high-pressure vote mutant survived"; exit 1; fi
if ! grep -q "failed" "$tmp/mutant.log"; then echo "FAIL: mutant failed unexpectedly"; exit 1; fi
echo "PASS: high-pressure voting mutant was detected"
