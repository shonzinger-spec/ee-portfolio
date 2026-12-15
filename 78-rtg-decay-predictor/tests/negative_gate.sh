#!/bin/sh
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -R "$src/rtg" "$src/tests" "$tmp/"
python3 - "$tmp/rtg/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
old='return math.log(2) / self.pu238_half_life_years'
assert old in s
p.write_text(s.replace(old, 'return math.log(2) / (2 * self.pu238_half_life_years)'))
PY
cd "$tmp"
if PYTHONPATH="$tmp" python3 -m unittest tests.test_model.RtgDecayTests.test_pu238_activity_and_heat_halve_at_half_life >/dev/null 2>&1; then
  echo "ERROR: isotope half-life mutant escaped" >&2
  exit 1
fi
echo "PASS: isotope half-life mutant rejected"
