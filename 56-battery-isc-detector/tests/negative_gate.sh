#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp -R battery_isc tests "$tmp/"
python3 - "$tmp/battery_isc/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1]); s = p.read_text()
old = "below_alarm = conductance_outlier & (consensus_drop >= cfg.isc_voltage_consensus_drop_v)"
new = "below_alarm = np.zeros_like(conductance, dtype=bool)  # MUTANT: disable structural alarm"
assert old in s
p.write_text(s.replace(old, new))
PY
set +e
output="$(cd "$tmp" && PYTHONPATH="$tmp" python3 -m pytest -q tests/test_model.py::test_injected_isc_is_flagged_within_expected_window 2>&1)"
status=$?
set -e
if [[ "$status" -eq 0 ]]; then
  echo "FAIL: disabling ISC threshold unexpectedly passed detector test"
  exit 1
fi
if ! grep -q "assert fault_step >= 0" <<<"$output"; then
  echo "$output"
  echo "FAIL: mutant failed for an unexpected reason"
  exit 1
fi
echo "PASS: disabled ISC threshold causes injected-fault detection test to fail"
