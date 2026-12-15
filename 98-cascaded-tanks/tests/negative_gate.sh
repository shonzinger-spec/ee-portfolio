#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp -R "$root/tankcascade" "$tmp/tankcascade"
cp "$root/tests/test_cascade.py" "$tmp/test_cascade.py"
python - "$tmp/tankcascade/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); text=p.read_text()
old='flow_sp=level_pid.update(setpoint,float(level2[i]),config.outer_period_s,\n                                     output_bias=model_feedforward)'
new='flow_sp=0.0  # mutant disables outer-to-inner cascade setpoint'
if old not in text: raise SystemExit('could not locate cascade flow-setpoint update')
p.write_text(text.replace(old,new,1))
PY
set +e
(cd "$tmp" && PYTHONPATH="$tmp" pytest -q test_cascade.py -k 'nested_controllers or fast_inner' ) >"$tmp/mutant.log" 2>&1
status=$?
set -e
cat "$tmp/mutant.log"
if [ "$status" -eq 0 ]; then echo "FAIL: disabled-cascade mutant survived"; exit 1; fi
if ! grep -q "failed" "$tmp/mutant.log"; then echo "FAIL: mutant failed unexpectedly"; exit 1; fi
echo "PASS: disabled-cascade mutant was detected"
