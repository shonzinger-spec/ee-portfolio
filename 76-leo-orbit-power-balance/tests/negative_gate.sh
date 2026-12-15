#!/bin/sh
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -R "$src/orbit" "$src/tests" "$tmp/"
python3 - "$tmp/orbit/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
old='energy_wh - delivered * cfg.dt_s / (3600 * cfg.discharge_efficiency)'
new='energy_wh - delivered * cfg.dt_s * cfg.discharge_efficiency / 3600'
assert old in s
p.write_text(s.replace(old,new))
PY
cd "$tmp"
if PYTHONPATH="$tmp" python3 -m unittest tests.test_model.OrbitPowerTests.test_battery_soc_bounds_and_energy_balance >/dev/null 2>&1; then
  echo "ERROR: discharge-efficiency mutant escaped" >&2
  exit 1
fi
echo "PASS: battery energy mutant rejected"
