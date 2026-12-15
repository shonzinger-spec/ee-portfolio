#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R "$ROOT/loopshape" "$ROOT/tests" "$ROOT/examples" "$TMP/"
python3 - "$TMP/loopshape/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
old='    return cases\n\n\ndef plant_frequency'
assert s.count(old)==1, "plant uncertainty enumeration is missing or ambiguous"
p.write_text(s.replace(old,'    return cases[:1]\n\n\ndef plant_frequency',1))
PY
if (cd "$TMP" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TMP" python3 -m unittest discover -s tests -p 'test_loopshape.py' -k 'uncertainty_set_covers'); then
  echo "ERROR: nominal-only uncertainty mutant passed corner-coverage test" >&2
  exit 1
else
  echo "PASS: nominal-only uncertainty mutant is rejected by corner-coverage test"
fi
