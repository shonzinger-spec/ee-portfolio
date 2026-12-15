#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R "$ROOT/n4sid" "$ROOT/tests" "$TMP/"
python3 - "$TMP/n4sid/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); s=p.read_text()
old='projected_past = yf_perp @ wp_perp.T @ np.linalg.pinv(gram) @ wp'
assert s.count(old)==1, "past-data projection is absent or ambiguous"
p.write_text(s.replace(old, 'projected_past = np.eye(yf.shape[0], yf.shape[1]) * 1e-3', 1))
PY
if (cd "$TMP" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TMP" python3 -m unittest discover -s tests -p 'test_n4sid.py' -k 'recovers_transfer_behavior'); then
  echo "ERROR: unrelated-projection mutant passed the transfer-behavior gate" >&2
  exit 1
else
  echo "PASS: unrelated-projection mutant is rejected by transfer-behavior gate"
fi
