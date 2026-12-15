#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/fall_fsm" "$root/tests" "$tmp/"
python3 - "$tmp/fall_fsm/detector.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
target='orientation >= config.orientation_change_deg and'
if s.count(target) != 1: raise SystemExit('orientation-gate mutation target changed')
p.write_text(s.replace(target,'True and'))
PY
set +e
(cd "$tmp" && PYTHONPATH="$tmp" python3 -m pytest -q tests/test_detector.py -k near_fall) >"$tmp/mutant.log" 2>&1
status=$?
set -e
if [ "$status" -eq 0 ] || ! grep -F 'failed' "$tmp/mutant.log" >/dev/null; then
    cat "$tmp/mutant.log"; echo 'FAIL: near-fall test did not reject removed posture gating'; exit 1
fi
echo 'PASS: near-fall test rejected the removed orientation-gate mutant'
