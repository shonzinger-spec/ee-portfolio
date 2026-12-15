#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/bubble_demod" "$root/tests" "$tmp/"
python3 - "$tmp/bubble_demod/dsp.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
target='raw_alarm = (score >= config.z_threshold) & ~baseline'
if s.count(target) != 1: raise SystemExit('alarm-threshold mutation target changed')
p.write_text(s.replace(target,'raw_alarm = (score >= -config.z_threshold) & ~baseline'))
PY
set +e
(cd "$tmp" && PYTHONPATH="$tmp" python3 -m pytest -q tests/test_dsp.py -k quiet_record) >"$tmp/mutant.log" 2>&1
status=$?
set -e
if [ "$status" -eq 0 ] || ! grep -F 'failed' "$tmp/mutant.log" >/dev/null; then
    cat "$tmp/mutant.log"; echo 'FAIL: quiet-record test did not reject the threshold mutant'; exit 1
fi
echo 'PASS: quiet-record test rejected the inverted alarm-threshold mutant'
