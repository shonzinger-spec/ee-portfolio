#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/traction" "$root/tests" "$tmp/"
python3 - "$tmp/traction/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
old = '_stamp_edge(rows, cols, data, int(rail_idx[i]), int(bar0[i]), config.rail_concrete_resistance_ohm_per_cell * 2)'
assert old in s
p.write_text(s.replace(old, old.replace('config.rail_concrete_resistance_ohm_per_cell * 2', '1e30'), 1))
PY
if (cd "$tmp" && PYTHONPATH="$tmp" python3 -m pytest -q tests) >"$tmp/result.log" 2>&1; then
    cat "$tmp/result.log"
    echo "ERROR: missing rail-to-mesh coupling survived" >&2
    exit 1
fi
cat "$tmp/result.log"
echo "PASS: rail-to-mesh coupling mutant was rejected"
