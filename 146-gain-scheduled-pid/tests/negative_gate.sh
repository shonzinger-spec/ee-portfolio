#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R "$ROOT/gainpid" "$ROOT/tests" "$ROOT/examples" "$TMP/"
python3 - "$TMP/gainpid/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
old='return tuple(float(np.interp(reference,schedule.reference,values))'
assert s.count(old)==1, "linear gain interpolation is missing or ambiguous"
mutant='return tuple(float(np.interp(schedule.reference[len(schedule.reference)//2],schedule.reference,values))'
p.write_text(s.replace(old,mutant,1))
PY
if (cd "$TMP" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TMP" python3 -m unittest discover -s tests -p 'test_gainpid.py' -k 'gain_schedule_interpolates'); then
  echo "ERROR: constant-midpoint gain mutant passed interpolation test" >&2
  exit 1
else
  echo "PASS: constant-midpoint gain mutant is rejected by interpolation test"
fi
