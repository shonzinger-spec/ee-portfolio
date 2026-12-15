#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp -R "$root/interconnect" "$tmp/interconnect"
cp "$root/tests/test_solver.py" "$tmp/test_solver.py"
python - "$tmp/interconnect/solver.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);text=p.read_text()
old='er[mask[:,0],:]=relative_override if relative_override is not None else layer.relative_permittivity'
new='er[mask[:,0],:]=1.0'
if old not in text:raise SystemExit('could not locate dielectric material assignment')
p.write_text(text.replace(old,new,1))
PY
set +e
(cd "$tmp" && PYTHONPATH="$tmp" pytest -q test_solver.py -k 'homogeneous_dielectric or matrices_are_physical') >"$tmp/mutant.log" 2>&1
status=$?
set -e
cat "$tmp/mutant.log"
if [ "$status" -eq 0 ];then echo "FAIL: dielectric-contrast mutant survived";exit 1;fi
if ! grep -q "failed" "$tmp/mutant.log";then echo "FAIL: mutant failed unexpectedly";exit 1;fi
echo "PASS: dielectric-contrast mutant was detected"
