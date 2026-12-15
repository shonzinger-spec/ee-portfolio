#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
temporary_dir=$(mktemp -d)
trap 'rm -rf "$temporary_dir"' EXIT HUP INT TERM
cp -R "$root/pv_mppt" "$temporary_dir/pv_mppt"
python - "$temporary_dir/pv_mppt/mppt.py" <<'PY'
from pathlib import Path
import sys
path = Path(sys.argv[1])
source = path.read_text()
original = 'if power_slope > slope_tolerance_a:\n        return 1'
mutant = 'if power_slope > slope_tolerance_a:\n        return -1'
if source.count(original) != 1:
    raise SystemExit("mutation target changed; refusing unisolated negative gate")
path.write_text(source.replace(original, mutant))
PY
if (cd "$temporary_dir" && PYTHONPATH="$temporary_dir" python -m pytest -q \
    "$root/tests/test_mppt.py::test_incremental_conductance_direction_uses_power_slope") \
    >"$temporary_dir/mutant.log" 2>&1; then
    echo "FAIL: incremental-conductance test survived the reversed-direction mutant"
    exit 1
fi
if ! grep -F "assert incremental_conductance_direction" "$temporary_dir/mutant.log" >/dev/null; then
    cat "$temporary_dir/mutant.log"
    echo "FAIL: mutant failed for an unexpected reason"
    exit 1
fi
echo "PASS: direction test rejected reversed incremental-conductance mutant"
