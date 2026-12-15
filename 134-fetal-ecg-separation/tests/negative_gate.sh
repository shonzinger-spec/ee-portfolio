#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R "$ROOT/fetal_ecg" "$ROOT/tests" "$ROOT/examples" "$TMP/"
python3 - "$TMP/fetal_ecg/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
text = p.read_text()
needle = "fetal_component = ica_sources[:, fetal_index]"
assert text.count(needle) == 1, "component selection not found; refusing ineffective mutant"
p.write_text(text.replace(needle, "fetal_component = ica_sources[:, maternal_index]", 1))
PY
if (cd "$TMP" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TMP" python3 -m unittest discover -s tests -p 'test_pipeline.py' -k 'high_crosstalk_separation'); then
  echo "ERROR: maternal-component selection mutant passed fetal-QRS gate" >&2
  exit 1
else
  echo "PASS: maternal-component selection mutant is rejected by fetal-QRS gate"
fi
