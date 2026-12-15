#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/wsp" "$root/tests" "$tmp/"
python3 - "$tmp/wsp/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
old = "target_torque = min(requested, cap)"
assert old in s
p.write_text(s.replace(old, "target_torque = requested"))
PY
if (cd "$tmp" && PYTHONPATH="$tmp" python3 -m pytest -q tests) >"$tmp/result.log" 2>&1; then
    cat "$tmp/result.log"
    echo "ERROR: torque-cap bypass mutant survived" >&2
    exit 1
fi
cat "$tmp/result.log"
echo "PASS: torque-cap bypass mutant was rejected"
