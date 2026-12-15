#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
temporary_dir=$(mktemp -d)
trap 'rm -rf "$temporary_dir"' EXIT HUP INT TERM
cp -R "$root/relay_coord" "$temporary_dir/relay_coord"
python - "$temporary_dir/relay_coord/coordination.py" <<'PY'
from pathlib import Path
import sys
path = Path(sys.argv[1])
source = path.read_text()
original = 'backup_times - primary_times[p_index] >= minimum_margin_s - 1e-9'
mutant = 'backup_times - primary_times[p_index] >= -1e-9'
if source.count(original) != 1:
    raise SystemExit("mutation target changed; refusing unisolated negative gate")
path.write_text(source.replace(original, mutant))
PY
if (cd "$temporary_dir" && PYTHONPATH="$temporary_dir" python -m pytest -q \
    "$root/tests/test_coordination.py::test_optimizer_selects_load_safe_sensitive_coordinated_settings") \
    >"$temporary_dir/mutant.log" 2>&1; then
    echo "FAIL: coordination test survived the disabled-margin mutant"
    exit 1
fi
if ! grep -F "assert all(row[\"coordinated\"] for row in rows)" "$temporary_dir/mutant.log" >/dev/null; then
    cat "$temporary_dir/mutant.log"
    echo "FAIL: mutant failed for an unexpected reason"
    exit 1
fi
echo "PASS: coordination test rejected the zero-margin mutant"
