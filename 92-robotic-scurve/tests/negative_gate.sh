#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp -R "$root/scurve" "$tmp/scurve"
cp "$root/tests/test_planner.py" "$tmp/test_planner.py"
python - "$tmp/scurve/planner.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); source=p.read_text()
old='(1.0, 0.0, -1.0, 0.0, -1.0, 0.0, 1.0)'
new='(1.0, 0.0, -1.0, 0.0, -1.0, 0.0, -1.0)'
if old not in source: raise SystemExit('could not locate final-jerk sequence')
p.write_text(source.replace(old,new,1))
PY
set +e
(cd "$tmp" && PYTHONPATH="$tmp" pytest -q test_planner.py -k 'exact_seven or triangular') >"$tmp/mutant.log" 2>&1
status=$?
set -e
cat "$tmp/mutant.log"
if [ "$status" -eq 0 ]; then echo "FAIL: final-segment jerk mutant survived"; exit 1; fi
if ! grep -q "failed" "$tmp/mutant.log"; then echo "FAIL: mutant failed unexpectedly"; exit 1; fi
echo "PASS: final-segment jerk mutant was detected"
