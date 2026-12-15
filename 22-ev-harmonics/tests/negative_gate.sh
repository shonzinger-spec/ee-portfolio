#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
temporary_dir=$(mktemp -d)
trap 'rm -rf "$temporary_dir"' EXIT HUP INT TERM
cp -R "$root/power_quality" "$temporary_dir/power_quality"
python - "$temporary_dir/power_quality/harmonics.py" <<'PY'
from pathlib import Path
import sys
path = Path(sys.argv[1])
source = path.read_text()
original = 'best_objective = float("inf")'
comparison = 'if objective < best_objective:'
if source.count(original) != 1 or source.count(comparison) != 1:
    raise SystemExit("mutation target changed; refusing unisolated negative gate")
source = source.replace(original, 'best_objective = float("-inf")')
source = source.replace(comparison, 'if objective > best_objective:')
path.write_text(source)
PY
if (cd "$temporary_dir" && PYTHONPATH="$temporary_dir" python -m pytest -q \
    "$root/tests/test_harmonics.py::test_fleet_waveform_and_filter_sizing_are_finite_and_reducing") \
    >"$temporary_dir/mutant.log" 2>&1; then
    echo "FAIL: filter-sizing test survived the maximize-objective mutant"
    exit 1
fi
if ! grep -F "assert after <= before" "$temporary_dir/mutant.log" >/dev/null; then
    cat "$temporary_dir/mutant.log"
    echo "FAIL: mutant failed for an unexpected reason"
    exit 1
fi
echo "PASS: filter test rejected the maximize-objective mutant"
