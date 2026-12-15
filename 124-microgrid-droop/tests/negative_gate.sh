#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)";tmp="$(mktemp -d)";trap 'rm -rf "$tmp"' EXIT
cp -R "$root/droop" "$root/tests" "$tmp/"
python - "$tmp/droop/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text();needle='g.p_ref_mw-(freq-grid.nominal_hz)/g.mp_hz_per_mw'
assert needle in s
p.write_text(s.replace(needle,'g.p_ref_mw',1))
PY
if (cd "$tmp" && PYTHONPATH=. pytest -q tests/test_model.py::test_islanded_load_step_shares_active_power_by_droop);then echo 'FAIL: P-f droop-bypass mutant escaped';exit 1;else echo 'PASS: P-f droop-bypass mutant detected';fi
