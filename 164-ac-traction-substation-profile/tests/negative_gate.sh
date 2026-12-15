#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/traction" "$root/tests" "$tmp/"
python3 - "$tmp/traction/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
old='PAIR_ENDPOINTS = {"AB": (0, 1), "BC": (1, 2), "CA": (2, 0)}'
assert old in s
p.write_text(s.replace(old, 'PAIR_ENDPOINTS = {"AB": (0, 1), "BC": (0, 1), "CA": (0, 1)}'))
PY
if (cd "$tmp" && PYTHONPATH="$tmp" python3 -m pytest -q tests) >"$tmp/result.log" 2>&1; then
    cat "$tmp/result.log"
    echo "ERROR: phase-pair mapping mutant survived" >&2
    exit 1
fi
cat "$tmp/result.log"
echo "PASS: phase-pair mapping mutant was rejected"
