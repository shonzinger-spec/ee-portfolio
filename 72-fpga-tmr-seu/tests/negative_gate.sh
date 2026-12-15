#!/bin/sh
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -R "$src/rtl" "$src/tmr" "$src/tests" "$tmp/"
python3 - "$tmp/rtl/tmr_pipeline.v" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); s=p.read_text()
old='assign voted_state = (state_a & state_b) | (state_b & state_c) | (state_a & state_c);'
assert old in s
p.write_text(s.replace(old, 'assign voted_state = state_a;'))
PY
cd "$tmp"
if PYTHONPATH="$tmp" python3 -m unittest tests.test_sim.TmrSimulationTests.test_single_replica_seus_are_corrected >/dev/null 2>&1; then
  echo "ERROR: first-lane voter mutant escaped" >&2
  exit 1
fi
echo "PASS: first-lane voter mutant rejected"
