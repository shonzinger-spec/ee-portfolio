#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R "$ROOT/anesthesia_sim" "$ROOT/tests" "$ROOT/examples" "$TMP/"
python3 - "$TMP/anesthesia_sim/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
text = p.read_text()
needle = "desired = float(np.clip(cfg.kp_command_per_bis * error + integral, 0, cfg.max_command))"
assert text.count(needle) == 1, "actuator upper clamp not found; refusing ineffective mutant"
p.write_text(text.replace(needle, "desired = float(cfg.kp_command_per_bis * error + integral)", 1))
PY
if (cd "$TMP" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TMP" python3 -m unittest discover -s tests -p 'test_model.py' -k 'actuator_upper_bound'); then
  echo "ERROR: actuator upper-bound bypass mutant passed" >&2
  exit 1
else
  echo "PASS: actuator upper-bound bypass mutant is rejected"
fi
