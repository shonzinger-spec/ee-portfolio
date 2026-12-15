#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp -R "$here/finfet_leakage" "$here/tests" "$tmp/"
python - "$tmp/finfet_leakage/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
needle='exponent=2.0*math.sqrt(2.0*mass_ratio*M0*Q)*action_ev_root_m/HBAR'
assert needle in s
p.write_text(s.replace(needle,'exponent=0.0',1))
PY
if (cd "$tmp" && PYTHONPATH=. pytest -q tests/test_model.py::test_gate_direct_tunneling_responds_to_oxide_thickness_and_dielectric); then
  echo "FAIL: disabled WKB barrier escaped"
  exit 1
else
  echo "PASS: disabled WKB barrier was detected"
fi
