#!/bin/sh
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -R "$src/groundgrid" "$src/tests" "$tmp/"
python3 - "$tmp/groundgrid/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); s=p.read_text()
old='body_factor = 0.116 if cfg.body_weight_kg == 50 else 0.157'
assert old in s
p.write_text(s.replace(old, 'body_factor = 0.016 if cfg.body_weight_kg == 50 else 0.157'))
PY
cd "$tmp"
if PYTHONPATH="$tmp" python3 -m unittest tests.test_model.GroundGridTests.test_ieee80_50kg_published_tolerance_example >/dev/null 2>&1; then
  echo "ERROR: tolerable-voltage-factor mutant escaped" >&2
  exit 1
fi
echo "PASS: tolerable-voltage-factor mutant rejected"
