#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R "$ROOT/ci_dsp" "$ROOT/tests" "$TMP/"
python3 - "$TMP/ci_dsp/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
old = 'key=lambda i: (-envelopes[frame_i, i], i)'
assert s.count(old) == 1, "strongest-channel selection expression missing or ambiguous"
p.write_text(s.replace(old, 'key=lambda i: (envelopes[frame_i, i], i)', 1))
PY
if (cd "$TMP" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TMP" python3 -m unittest discover -s tests -p 'test_ci_dsp.py' -k 'dominant_tone_band'); then
  echo "ERROR: weakest-channel mutant passed dominant-band gate" >&2
  exit 1
else
  echo "PASS: weakest-channel mutant is rejected by dominant-band gate"
fi
