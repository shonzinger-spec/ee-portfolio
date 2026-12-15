#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/opamp_model" "$root/tests" "$tmp/"
python3 - "$tmp/opamp_model/generic_opamp.sub" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); s=p.read_text()
old='BOUT OUT 0 I=-min(max((V(NDRV)-V(OUT))/ROUT,-IMAX),IMAX)'
new='BOUT OUT 0 I=-(V(NDRV)-V(OUT))/ROUT'
if s.count(old) != 1: raise SystemExit('mutation target changed; refusing negative gate')
p.write_text(s.replace(old,new))
PY
log="$tmp/mutant.log"
(cd "$tmp/tests/decks" && ngspice -b current_limit.cir) >"$log" 2>&1
current=$(sed -n 's/^max_load_current[[:space:]]*=[[:space:]]*\([-+0-9.eE]*\).*/\1/p' "$log" | head -1)
python3 - "$current" <<'PY'
import sys
value=float(sys.argv[1])
if value <= 0.030: raise SystemExit(f'FAIL: mutant unexpectedly limited current to {value} A')
print(f'PASS: unlimited-current mutant reaches {value:.3f} A and fails the 30 mA acceptance limit')
PY
