#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp -R include src tests Makefile "$tmp/"
python3 - "$tmp/src/hvil_monitor.c" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1]); s = p.read_text()
old = "period_ok = delta >= low && delta <= high;"
assert old in s
p.write_text(s.replace(old, "(void)delta; (void)low; (void)high; period_ok = true; /* MUTANT: accept EMI timing */"))
PY
set +e
output="$(cd "$tmp" && make build/test_hvil >/dev/null && ./build/test_hvil --emi-only 2>&1)"
status=$?
set -e
if [[ "$status" -eq 0 ]]; then
  echo "FAIL: EMI-period mutant unexpectedly passed"
  exit 1
fi
if ! grep -q "FAIL: EMI burst remains rejected" <<<"$output"; then
  echo "$output"
  echo "FAIL: mutant failed for an unexpected reason"
  exit 1
fi
echo "PASS: disabling edge-period debounce fails the EMI break test"
