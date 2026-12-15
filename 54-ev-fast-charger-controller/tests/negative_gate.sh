#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp -R evcharger "$tmp/evcharger"
python3 - "$tmp/evcharger/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1]); s = p.read_text()
old = "if core_temp_c >= 55.0:\n        return 0.0, \"THERMAL_CUTOFF\""
new = "if core_temp_c >= 55.0:\n        return profile_current_a, \"THERMAL_LEVEL_2\"  # MUTANT: omit thermal cutoff"
assert old in s
p.write_text(s.replace(old, new))
PY
(cd "$tmp" && PYTHONPATH="$tmp" python3 - <<'PY'
from evcharger.model import Pack, simulate
out = simulate(duration_s=5, pack=Pack(initial_core_temp_c=55.0))
assert out["current_a"][1] > 0.0, "thermal cutoff mutant did not bypass the cutoff invariant"
print("PASS: thermal-cutoff mutant charges above the 55 C protection threshold")
PY
)
