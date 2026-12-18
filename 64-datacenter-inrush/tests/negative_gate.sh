#!/bin/sh
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -R "$src/inrush" "$src/tests" "$tmp/"
python3 - "$tmp/inrush/__main__.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); s=p.read_text()
s=s.replace('out_upper_limit=0.10', 'out_upper_limit=1e6')
p.write_text(s)
PY
cd "$tmp"
if PYTHONPATH="$tmp" python3 -m unittest tests.test_inrush.InrushTests.test_three_phase_delta_wye_and_hysteresis >/dev/null 2>&1; then
  echo "ERROR: saturation-limit mutant escaped" >&2
  exit 1
fi
echo "PASS: saturation-limit mutant rejected"
