#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R "$ROOT/deadbeat" "$ROOT/tests" "$ROOT/examples" "$TMP/"
python3 - "$TMP/deadbeat/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
old_accel='saturated=float(np.clip(raw,-cfg.acceleration_limit,cfg.acceleration_limit))'
old_dac='counts=int(np.clip(counts,-cfg.dac_limit_counts,cfg.dac_limit_counts))'
assert s.count(old_accel)==1 and s.count(old_dac)==1, "acceleration or signed DAC clamp missing"
s=s.replace(old_accel,'saturated=float(raw)',1)
s=s.replace(old_dac,'counts=int(counts)',1)
p.write_text(s)
PY
if (cd "$TMP" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TMP" python3 -m unittest discover -s tests -p 'test_deadbeat.py' -k 'dac_limit_is_hard'); then
  echo "ERROR: DAC-code clamp-bypass mutant passed DAC-limit test" >&2
  exit 1
else
  echo "PASS: DAC-code clamp-bypass mutant is rejected by DAC-limit test"
fi
