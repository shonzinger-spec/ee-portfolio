#!/bin/sh
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -R "$src/microgrid" "$src/tests" "$tmp/"
python3 - "$tmp/microgrid/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); s=p.read_text()
old='phase_error_deg <= cfg.sync_phase_limit_deg and\n                        freq_error <= cfg.sync_frequency_limit_hz'
new='True and\n                        True'
assert old in s
p.write_text(s.replace(old,new))
PY
cd "$tmp"
if PYTHONPATH="$tmp" python3 -m unittest tests.test_model.FlywheelMicrogridTests.test_out_of_phase_machine_is_held_open >/dev/null 2>&1; then
  echo "ERROR: sync-interlock mutant escaped" >&2
  exit 1
fi
echo "PASS: sync-interlock mutant rejected"
