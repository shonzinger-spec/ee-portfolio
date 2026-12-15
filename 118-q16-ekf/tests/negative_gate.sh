#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)";tmp="$(mktemp -d)";trap 'rm -rf "$tmp"' EXIT
cp -R "$root/include" "$root/src" "$root/tests/test_ekf.c" "$tmp/"
python - "$tmp/src/q16_ekf.c" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text();needle='if(det==0)return false;'
assert needle in s
p.write_text(s.replace(needle,'return false;if(det==0)return false;',1))
PY
cc -std=c11 -Wall -Wextra -Werror -pedantic -I"$tmp/include" "$tmp/src/q16_ekf.c" "$tmp/test_ekf.c" -o "$tmp/test"
if "$tmp/test"; then echo 'FAIL: inverse-bypass mutant escaped';exit 1;else echo 'PASS: inverse-bypass mutant detected';fi
