#!/bin/sh
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -R "$src/busway" "$src/tests" "$tmp/"
python3 - "$tmp/busway/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); s=p.read_text()
old='COPPER_ALPHA_PER_C = 0.00393'
assert old in s
p.write_text(s.replace(old, 'COPPER_ALPHA_PER_C = 0.0'))
PY
cd "$tmp"
if PYTHONPATH="$tmp" python3 -m unittest tests.test_model.BuswayThermalTests.test_temperature_coefficient_increases_resistance >/dev/null 2>&1; then
  echo "ERROR: constant-resistance mutant escaped" >&2
  exit 1
fi
echo "PASS: constant-resistance mutant rejected"
