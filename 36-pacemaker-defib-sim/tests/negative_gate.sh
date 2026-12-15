#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/sim" "$root/tests" "$tmp/"
mkdir -p "$tmp/results"
python3 - "$tmp/sim/defib_protection.cir" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
for line in ('D1 CLAMP1 HI CLAMP\n','D2 LO CLAMP1 CLAMP\n','D3 AMP HI CLAMP\n','D4 LO AMP CLAMP\n'):
    if s.count(line) != 1: raise SystemExit('secondary clamp mutation target changed')
    s=s.replace(line, '* mutant removed ' + line)
p.write_text(s)
PY
(cd "$tmp" && ngspice -b sim/defib_protection.cir > mutant.log 2>&1)
if ! grep -Eq 'max_amp[[:space:]]*=[[:space:]]*[0-9]+\.[0-9]+e\+?[0-9]+' "$tmp/mutant.log"; then
    cat "$tmp/mutant.log"; echo 'FAIL: mutant run did not report max_amp'; exit 1
fi
value=$(sed -n 's/.*max_amp[[:space:]]*=[[:space:]]*\([-+0-9.eE]*\).*/\1/p' "$tmp/mutant.log" | head -1)
python3 - "$value" <<'PY'
import sys
v=float(sys.argv[1])
if v <= 6.5: raise SystemExit(f'FAIL: clamp-removal mutant stayed below threshold ({v} V)')
print(f'PASS: clamp-removal mutant drives the amplifier node to {v:.1f} V, above the 6.5 V screening threshold')
PY
