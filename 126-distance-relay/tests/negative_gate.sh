#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R "$ROOT/distance_relay" "$ROOT/tests" "$TMP/"
python3 - "$TMP/distance_relay/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
text = p.read_text()
needle = "return abs(z - center) <= radius + tolerance * max(1.0, radius)"
assert needle in text, "mho comparator not found; refusing to run an ineffective mutant"
p.write_text(text.replace(needle, "return False", 1))
PY
if (cd "$TMP" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TMP" python3 -m unittest discover -s tests -p 'test_relay.py' -k 'selects_innermost_containing_zone'); then
  echo "ERROR: mho comparator bypass mutant passed its rejection test" >&2
  exit 1
else
  echo "PASS: comparator bypass mutant is rejected by zone-selection test"
fi
