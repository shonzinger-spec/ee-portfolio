#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)";tmp="$(mktemp -d)";trap 'rm -rf "$tmp"' EXIT
cp -R "$here/sram_snm" "$here/tests" "$tmp/"
python - "$tmp/sram_snm/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text();needle='if wl<=0:return 0.0'
assert needle in s
p.write_text(s.replace(needle,'if wl<=0:return 0.0\n    if wl>0:return 0.0',1))
PY
if (cd "$tmp" && PYTHONPATH=. pytest -q tests/test_model.py::test_snm_extracts_bounded_hold_and_read_margins); then echo 'FAIL: access-device mutant escaped';exit 1;else echo 'PASS: access-device mutant detected';fi
