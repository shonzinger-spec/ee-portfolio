#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)";tmp="$(mktemp -d)";trap 'rm -rf "$tmp"' EXIT
cp -R "$root/psse" "$root/tests" "$tmp/"
python - "$tmp/psse/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text();needle='if result.normalized_residual[idx]<=threshold:return result'
assert needle in s
p.write_text(s.replace(needle,'if True:return result',1))
PY
if (cd "$tmp" && PYTHONPATH=. pytest -q tests/test_model.py::test_robust_wls_rejects_injected_scada_outlier);then echo 'FAIL: bad-data filter mutant escaped';exit 1;else echo 'PASS: bad-data filter mutant detected';fi
