#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/reflection" "$root/tests" "$tmp/"
python3 - "$tmp/reflection/model.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
old = "reflected = 0.5 * (waveform.voltage_v - z0_ohm * waveform.current_a)"
assert old in s
p.write_text(s.replace(old, "reflected = 0.5 * (waveform.voltage_v + z0_ohm * waveform.current_a)"))
PY
if (cd "$tmp" && PYTHONPATH="$tmp" python3 -m pytest -q tests) >"$tmp/result.log" 2>&1; then
    cat "$tmp/result.log"
    echo "ERROR: reflected-wave sign mutant survived" >&2
    exit 1
fi
cat "$tmp/result.log"
echo "PASS: reflected-wave sign mutant was rejected"
