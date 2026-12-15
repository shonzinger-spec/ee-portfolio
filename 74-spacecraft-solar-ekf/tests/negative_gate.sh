#!/bin/sh
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -R "$src/solar" "$src/tests" "$tmp/"
python3 - "$tmp/solar/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); s=p.read_text()
old='current_model(min(0.95, degradation_hat + eps)) -\n                          current_model(max(0.0, degradation_hat - eps))'
new='current_model(max(0.0, degradation_hat - eps)) -\n                          current_model(min(0.95, degradation_hat + eps))'
assert old in s
p.write_text(s.replace(old,new))
PY
cd "$tmp"
if PYTHONPATH="$tmp" python3 -m unittest tests.test_model.SolarDualEkfTests.test_long_run_has_finite_bounded_states >/dev/null 2>&1; then
  echo "ERROR: degradation-sensitivity mutant escaped" >&2
  exit 1
fi
echo "PASS: degradation-sensitivity mutant rejected"
