#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/flyback_optimizer" "$root/data" "$tmp/"
python3 - "$tmp/data/example_design.json" <<'PY'
import json
from pathlib import Path
import sys
p=Path(sys.argv[1]); d=json.loads(p.read_text()); d['max_flux_density_t']=0.00001
p.write_text(json.dumps(d))
PY
python3 - "$tmp/flyback_optimizer/design.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); s=p.read_text()
gate='                if flux_density >= max_flux:\n                    continue\n'
if s.count(gate) != 1: raise SystemExit('saturation gate mutation target changed')
p.write_text(s.replace(gate, ''))
PY
(cd "$tmp" && PYTHONPATH="$tmp" python3 -m flyback_optimizer --core-data data/cores.csv --material-data data/materials.csv --spec data/example_design.json --output mutant.json) > "$tmp/run.log" 2>&1
python3 - "$tmp/mutant.json" <<'PY'
import json
from pathlib import Path
import sys
r=json.loads(Path(sys.argv[1]).read_text())
if not r['best'] or r['best']['flux_density_t'] <= 0.00001:
    raise SystemExit('FAIL: saturation mutant was not caught')
print(f"PASS: omitted saturation gate admits {r['best']['flux_density_t']:.4g} T above the 10 uT limit")
PY
