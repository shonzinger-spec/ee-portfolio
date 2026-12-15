#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
temporary_dir=$(mktemp -d)
trap 'rm -rf "$temporary_dir"' EXIT HUP INT TERM
cp -R "$root/fault_locator" "$temporary_dir/fault_locator"
python - "$temporary_dir/fault_locator/line.py" <<'PY'
from pathlib import Path
import sys
path = Path(sys.argv[1])
source = path.read_text()
original = '+ config.wave_velocity_m_s * (arrival_a_s - corrected_b_s)'
mutant = '- config.wave_velocity_m_s * (arrival_a_s - corrected_b_s)'
if source.count(original) != 1:
    raise SystemExit("mutation target changed; refusing unisolated negative gate")
path.write_text(source.replace(original, mutant))
PY
if (cd "$temporary_dir" && PYTHONPATH="$temporary_dir" python -m pytest -q \
    "$root/tests/test_locator.py::test_two_ended_location_meets_100_meter_tolerance") \
    >"$temporary_dir/mutant.log" 2>&1; then
    echo "FAIL: location test survived the reversed TDOA equation mutant"
    exit 1
fi
if ! grep -F "assert abs(estimate[\"distance_km\"] - distance_km) <= 0.10" "$temporary_dir/mutant.log" >/dev/null; then
    cat "$temporary_dir/mutant.log"
    echo "FAIL: mutant failed for an unexpected reason"
    exit 1
fi
echo "PASS: location test rejected the reversed TDOA equation mutant"
