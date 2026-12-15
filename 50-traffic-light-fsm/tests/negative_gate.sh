#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/rtl" "$root/tb" "$tmp/"
python3 - "$tmp/rtl/traffic_light_fsm.v" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
target='S_NS_GREEN, S_EM_NS_GREEN: ns_lamp_next=L_GREEN;'
if s.count(target) != 1: raise SystemExit('interlock mutation target changed')
p.write_text(s.replace(target,'S_NS_GREEN, S_EM_NS_GREEN: begin ns_lamp_next=L_GREEN; ew_lamp_next=L_GREEN; end'))
PY
set +e
iverilog -g2012 -Wall -s tb_traffic_light_fsm -o "$tmp/traffic.vvp" "$tmp"/rtl/*.v "$tmp/tb/tb_traffic_light_fsm.v" >"$tmp/mutant.log" 2>&1 && vvp "$tmp/traffic.vvp" >>"$tmp/mutant.log" 2>&1
status=$?
set -e
if [ "$status" -eq 0 ] || ! grep -Eq 'conflicting greens|bad initial NS green' "$tmp/mutant.log"; then
    cat "$tmp/mutant.log"; echo 'FAIL: traffic test did not reject the conflicting-green mutant'; exit 1
fi
echo 'PASS: intersection test rejected the conflicting-green mutant'
