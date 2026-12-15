#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp -R "$root/cncdda" "$tmp/cncdda"
cp "$root/tests/test_planner.py" "$tmp/test_planner.py"
python - "$tmp/cncdda/planner.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);text=p.read_text()
old='direction={name:(1 if deltas[name]>0 else -1 if deltas[name]<0 else 0) for name in names}'
new='direction={name:(1 if deltas[name]>0 else 1 if deltas[name]<0 else 0) for name in names}'
if old not in text:raise SystemExit('could not locate axis direction assignment')
p.write_text(text.replace(old,new,1))
PY
set +e
(cd "$tmp" && PYTHONPATH="$tmp" pytest -q test_planner.py -k 'exact_endpoints or multiple_segments or random_lines') >"$tmp/mutant.log" 2>&1
status=$?
set -e
cat "$tmp/mutant.log"
if [ "$status" -eq 0 ];then echo "FAIL: reversed-direction mutant survived";exit 1;fi
if ! grep -q "failed" "$tmp/mutant.log";then echo "FAIL: mutant failed unexpectedly";exit 1;fi
echo "PASS: reversed-direction mutant was detected"
