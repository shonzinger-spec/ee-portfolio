#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp -R "$root/scara" "$tmp/scara"
cp "$root/tests/test_kinematics.py" "$tmp/test_kinematics.py"
python - "$tmp/scara/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); text=p.read_text()
old='math.atan2(self.link2_m*sine,'
new='math.atan2(-self.link2_m*sine,'
if old not in text: raise SystemExit('could not locate inverse-kinematics branch term')
p.write_text(text.replace(old,new,1))
PY
set +e
(cd "$tmp" && PYTHONPATH="$tmp" pytest -q test_kinematics.py -k 'round_trip or path_is_tracked') >"$tmp/mutant.log" 2>&1
status=$?
set -e
cat "$tmp/mutant.log"
if [ "$status" -eq 0 ]; then echo "FAIL: inverse-kinematics mutant survived"; exit 1; fi
if ! grep -q "failed" "$tmp/mutant.log"; then echo "FAIL: mutant failed unexpectedly"; exit 1; fi
echo "PASS: inverse-kinematics mutant was detected"
