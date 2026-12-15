#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp -R "$here/cts_htree" "$here/tests" "$tmp/"
python - "$tmp/cts_htree/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
needle='effective_cap(child) + edge["capacitance_ff"] / 2'
assert needle in s
p.write_text(s.replace(needle, 'effective_cap(child)', 1))
PY
if (cd "$tmp" && PYTHONPATH=. pytest -q tests/test_model.py::test_elmore_delay_matches_single_wire_analytic_case); then
  echo "FAIL: broken half-wire-capacitance mutant escaped"
  exit 1
else
  echo "PASS: half-wire-capacitance mutant was detected"
fi
