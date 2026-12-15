#!/usr/bin/env bash
set -euo pipefail
project_root="$(cd "$(dirname "$0")/.." && pwd)"
temp_dir="$(mktemp -d)"
trap 'rm -rf "$temp_dir"' EXIT
cp -R "$project_root/cpw" "$temp_dir/cpw"
cp "$project_root/tests/test_model.py" "$temp_dir/test_model.py"
python - "$temp_dir/cpw/model.py" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
source = path.read_text()
old = "z_air = (ETA0_OHM / 2.0) / denominator"
new = "z_air = (ETA0_OHM / 2.0) / (denominator * 1.25)"
if old not in source:
    raise SystemExit("could not locate impedance equation to mutate")
path.write_text(source.replace(old, new, 1))
PY
set +e
(cd "$temp_dir" && PYTHONPATH="$temp_dir" pytest -q test_model.py -k 'zero_thickness or inverse_sizing') >"$temp_dir/mutant.log" 2>&1
status=$?
set -e
cat "$temp_dir/mutant.log"
if [ "$status" -eq 0 ]; then
  echo "FAIL: impedance-equation mutant survived"
  exit 1
fi
if ! grep -q "failed" "$temp_dir/mutant.log"; then
  echo "FAIL: mutant run failed for an unexpected reason"
  exit 1
fi
echo "PASS: expected impedance-equation mutant was detected"
