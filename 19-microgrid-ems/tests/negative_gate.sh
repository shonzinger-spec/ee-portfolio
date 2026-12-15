#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
temporary_dir=$(mktemp -d)
trap 'rm -rf "$temporary_dir"' EXIT HUP INT TERM
cp -R "$root/microgrid_ems" "$temporary_dir/microgrid_ems"
python - "$temporary_dir/microgrid_ems/dispatch.py" <<'PY'
from pathlib import Path
import sys
path = Path(sys.argv[1])
source = path.read_text()
original = "battery_power_kw: float = 100.0"
mutant = "battery_power_kw: float = 0.0"
if source.count(original) != 1:
    raise SystemExit("mutation target changed; refusing to run an unisolated negative gate")
path.write_text(source.replace(original, mutant))
PY
if (cd "$temporary_dir" && PYTHONPATH="$temporary_dir" python -m pytest -q "$root/tests/test_dispatch.py::test_time_of_use_spread_uses_battery_and_returns_to_initial_soc") >"$temporary_dir/mutant.log" 2>&1; then
    echo "FAIL: price-spread test survived the disabled-battery mutant"
    exit 1
fi
if ! grep -F "assert np.sum(result[\"charge_kw\"]) > 0.0" "$temporary_dir/mutant.log" >/dev/null; then
    cat "$temporary_dir/mutant.log"
    echo "FAIL: mutant failed for an unexpected reason"
    exit 1
fi
echo "PASS: price-spread test rejected the disabled-battery mutant"
