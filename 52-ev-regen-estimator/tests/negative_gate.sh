#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp -R evregen "$tmp/evregen"
python3 - "$tmp/evregen/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
old = "regen_dc[k] = min(motor_mech_cap * eta[k], charge_cap[k], soc_headroom_w)"
new = "regen_dc[k] = motor_mech_cap * eta[k]  # MUTANT: ignore battery charge cap"
assert old in s
p.write_text(s.replace(old, new))
PY
(cd "$tmp" && PYTHONPATH="$tmp" python3 - <<'PY'
import numpy as np
from evregen.model import Vehicle, simulate

out = simulate(np.arange(5.0), np.array([0., 12., 12., 4., 0.]),
               Vehicle(battery_charge_limit_kw=1.0))
assert np.max(out["regen_dc_w"]) > 1000.0, "mutant unexpectedly survived the charge-limit check"
print("PASS: charge-limit mutant violates the 1 kW battery limit")
PY
)
