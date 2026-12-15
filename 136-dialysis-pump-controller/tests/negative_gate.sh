#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R "$ROOT/include" "$ROOT/src" "$ROOT/tests" "$TMP/"
python3 - "$TMP/src/pump_controller.c" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
needle = '''    controller->outputs.motor_enable = false;
    controller->outputs.clamp_closed = true;
    controller->outputs.alarm_latched = true;
    controller->reset_timer_active = false;'''
assert s.count(needle) == 1, "safe output trip block not found; refusing ineffective mutant"
mutant = '''    controller->outputs.motor_enable = true; /* deliberate shutdown bypass mutant */
    controller->outputs.clamp_closed = true;
    controller->outputs.alarm_latched = true;
    controller->reset_timer_active = false;'''
p.write_text(s.replace(needle, mutant, 1))
PY
if cc -std=c11 -Wall -Wextra -Werror -Wconversion -Wshadow -pedantic \
    -I"$TMP/include" "$TMP/src/pump_controller.c" "$TMP/tests/test_pump_controller.c" \
    -o "$TMP/mutant" && "$TMP/mutant"; then
  echo "ERROR: motor-disable bypass mutant passed safe-output tests" >&2
  exit 1
else
  echo "PASS: motor-disable bypass mutant is rejected by safe-output tests"
fi
