#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R "$ROOT/lorenz" "$ROOT/tests" "$ROOT/examples" "$TMP/"
python3 - "$TMP/lorenz/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
old='return float(-(cfg.sigma+cfg.rho)*y-cfg.damping_gain*x)'
assert s.count(old)==1, "cross-term-canceling control law missing or ambiguous"
p.write_text(s.replace(old,'return float(-cfg.damping_gain*x)',1))
PY
if (cd "$TMP" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TMP" python3 -m unittest discover -s tests -p 'test_lorenz.py' -k 'analytical_derivative_matches_state_dot_product'); then
  echo "ERROR: cross-term cancellation mutant passed Lyapunov derivative test" >&2
  exit 1
else
  echo "PASS: cross-term cancellation mutant is rejected by Lyapunov derivative test"
fi
