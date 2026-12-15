#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/traction" "$root/tests" "$tmp/"
python3 - "$tmp/traction/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); s=p.read_text()
old='pc_req = p-pb'
assert old in s
p.write_text(s.replace(old, 'pc_req = 0.0', 1))
PY
if (cd "$tmp" && PYTHONPATH="$tmp" python3 -m pytest -q tests) >"$tmp/result.log" 2>&1; then
    cat "$tmp/result.log"
    echo "ERROR: battery-only power split mutant survived" >&2
    exit 1
fi
cat "$tmp/result.log"
echo "PASS: battery-bypass mutant was rejected"
