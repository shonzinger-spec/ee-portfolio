#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R "$ROOT/pwv" "$ROOT/tests" "$ROOT/examples" "$TMP/"
python3 - "$TMP/pwv/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
needles = [
    'carotid_conditioned = causal_moving_average(signals["carotid"])',
    'ppg_conditioned = causal_moving_average(signals["ppg"])',
]
for needle in needles:
    assert s.count(needle) == 1, f"conditioning step missing: {needle}"
s = s.replace(needles[0], 'carotid_conditioned = signals["carotid"]', 1)
s = s.replace(needles[1], 'ppg_conditioned = signals["ppg"]', 1)
p.write_text(s)
PY
if (cd "$TMP" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TMP" python3 -m unittest discover -s tests -p 'test_pwv.py' -k 'noisier_case'); then
  echo "ERROR: moving-average bypass mutant passed noisy-transit gate" >&2
  exit 1
else
  echo "PASS: conditioning bypass mutant is rejected by noisy-transit gate"
fi
