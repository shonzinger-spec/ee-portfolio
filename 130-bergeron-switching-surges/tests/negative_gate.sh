#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R "$ROOT/bergeron" "$ROOT/tests" "$ROOT/examples" "$TMP/"
python3 - "$TMP/bergeron/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
text = p.read_text()
needle = "incident_load[k] = incident[k - d]"
assert text.count(needle) == 1, "expected propagation-delay operation; refusing ineffective mutant"
p.write_text(text.replace(needle, "incident_load[k] = incident[k]", 1))
PY
if (cd "$TMP" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TMP" python3 -m unittest discover -s tests -p 'test_model.py' -k 'open_end_receives'); then
  echo "ERROR: zero-delay propagation mutant passed the delay-boundary test" >&2
  exit 1
else
  echo "PASS: zero-delay propagation mutant is rejected by the arrival-time test"
fi
