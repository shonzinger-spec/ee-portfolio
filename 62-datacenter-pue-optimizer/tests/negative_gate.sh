#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp -R dcpue tests data "$tmp/"
python3 - "$tmp/dcpue/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); s=p.read_text()
old = "econ_capacity = cells * p.econ_ua_kw_per_k * max("
new = "econ_capacity = 0.0  # MUTANT: disable water-side heat exchanger"
assert old in s
start=s.index(old)
end=s.index("\n            econ_load =", start)
s=s[:start]+new+s[end:]
p.write_text(s)
PY
set +e
output="$(cd "$tmp" && PYTHONPATH="$tmp" MPLCONFIGDIR="$tmp/mpl" PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q tests/test_model.py::test_cold_ambient_enables_economizer_and_load_balances 2>&1)"
status=$?
set -e
if [[ "$status" -eq 0 ]]; then
  echo "FAIL: disabled economizer unexpectedly passed cold-weather test"
  exit 1
fi
if ! grep -q "assert any(c\[\"economizer_load_kw\"\] > 0 for c in choices)" <<<"$output"; then
  echo "$output"
  echo "FAIL: mutant failed for an unexpected reason"
  exit 1
fi
echo "PASS: disabling economizer capacity fails cold-weather dispatch test"
