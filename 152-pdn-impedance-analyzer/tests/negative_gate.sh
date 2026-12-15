#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/pdn" "$root/tests" "$tmp/"
python3 - "$tmp/pdn/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
old = "total_admittance += 1 / z"
assert old in s
p.write_text(s.replace(old, "total_admittance += z"))
PY
if (cd "$tmp" && PYTHONPATH="$tmp" python3 -m pytest -q tests) >"$tmp/result.log" 2>&1; then
    cat "$tmp/result.log"
    echo "ERROR: faulty impedance-summation mutant survived" >&2
    exit 1
fi
cat "$tmp/result.log"
echo "PASS: faulty impedance-summation mutant was rejected"
