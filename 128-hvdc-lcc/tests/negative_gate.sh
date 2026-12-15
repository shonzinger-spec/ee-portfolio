#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R "$ROOT/hvdc_lcc" "$ROOT/tests" "$ROOT/examples" "$TMP/"
python3 - "$TMP/hvdc_lcc/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
text = p.read_text()
needle = "- cfg.kp_rad_per_pu * error_pu"
assert text.count(needle) == 2, "expected both PI proportional terms; refusing ineffective mutant"
p.write_text(text.replace(needle, "+ cfg.kp_rad_per_pu * error_pu"))
PY
if (cd "$TMP" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TMP" python3 -m unittest discover -s tests -p 'test_model.py' -k 'power_loop_recovers'); then
  echo "ERROR: wrong-sign firing-angle mutant passed the recovery test" >&2
  exit 1
else
  echo "PASS: wrong-sign firing-angle mutant is rejected by recovery test"
fi
