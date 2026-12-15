#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/thermal_via" "$root/tests" "$tmp/"
python3 - "$tmp/thermal_via/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
old = "for x, y in vias_xy:\n        edge(_index(0, y, x, nx, ny), _index(nl - 1, y, x, nx, ny), g_via)"
assert old in s
p.write_text(s.replace(old, "for x, y in ():\n        edge(_index(0, y, x, nx, ny), _index(nl - 1, y, x, nx, ny), g_via)"))
PY
if (cd "$tmp" && PYTHONPATH="$tmp" python3 -m pytest -q tests) >"$tmp/result.log" 2>&1; then
    cat "$tmp/result.log"
    echo "ERROR: via-conduction bypass mutant survived" >&2
    exit 1
fi
cat "$tmp/result.log"
echo "PASS: via-conduction bypass mutant was rejected"
