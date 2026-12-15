#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
temporary_dir=$(mktemp -d)
trap 'rm -rf "$temporary_dir"' EXIT HUP INT TERM
cp -R "$root/buck_control" "$temporary_dir/buck_control"
python - "$temporary_dir/buck_control/model.py" <<'PY'
from pathlib import Path
import sys
path = Path(sys.argv[1])
source = path.read_text()
original = 'max(0.0, (m2_a_per_s - m1_a_per_s) / 2.0)'
mutant = 'max(0.0, (m1_a_per_s - m2_a_per_s) / 2.0)'
if source.count(original) != 1:
    raise SystemExit("mutation target changed; refusing unisolated negative gate")
path.write_text(source.replace(original, mutant))
PY
if (cd "$temporary_dir" && PYTHONPATH="$temporary_dir" python -m pytest -q \
    "$root/tests/test_model.py::test_slope_compensation_meets_peak_current_mode_threshold_above_half_duty") \
    >"$temporary_dir/mutant.log" 2>&1; then
    echo "FAIL: slope-compensation test survived the reversed-slope mutant"
    exit 1
fi
if ! grep -F "minimum_compensation_a_per_s\"] == pytest.approx(12000.0)" "$temporary_dir/mutant.log" >/dev/null; then
    cat "$temporary_dir/mutant.log"
    echo "FAIL: mutant failed for an unexpected reason"
    exit 1
fi
echo "PASS: slope-compensation test rejected the reversed-slope mutant"
