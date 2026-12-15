#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp -R motornvh tests "$tmp/"
python3 - "$tmp/motornvh/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1]); s = p.read_text()
# Mutate only the injection target so the plant still runs but cancellation is disabled.
needle = "inj6_target = -torque6 / kt_local * amplitude_comp6 * np.sin(6 * theta + c.phase_6_rad + phase_advance6)"
replacement = "inj6_target = np.zeros(n)  # MUTANT: disable harmonic cancellation"
needle2 = "inj12_target = -torque12 / kt_local * amplitude_comp12 * np.sin(12 * theta + c.phase_12_rad + phase_advance12)"
replacement2 = "inj12_target = np.zeros(n)  # MUTANT: disable harmonic cancellation"
assert needle in s and needle2 in s
s = s.replace(needle, replacement).replace(needle2, replacement2)
p.write_text(s)
PY
set +e
output="$(cd "$tmp" && PYTHONPATH="$tmp" python3 -m pytest -q tests/test_model.py::test_feedforward_reduces_both_ordered_torque_ripple 2>&1)"
status=$?
set -e
if [[ "$status" -eq 0 ]]; then
  echo "FAIL: disabled feed-forward unexpectedly passed reduction test"
  exit 1
fi
if ! grep -q "assert comp\[\"torque_ripple_reduction_pct\"\] > 80.0" <<<"$output"; then
  echo "$output"
  echo "FAIL: mutant failed for an unexpected reason"
  exit 1
fi
echo "PASS: disabled harmonic injection fails the ripple-reduction test"
