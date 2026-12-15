#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)";tmp="$(mktemp -d)";trap 'rm -rf "$tmp"' EXIT
cp -R "$root/include" "$root/src" "$root/tests/test_profiler.c" "$tmp/"
python - "$tmp/src/profiler.c" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text();needle='s->total_cycles+=delta'
assert needle in s
p.write_text(s.replace(needle,'s->total_cycles+=0',1))
PY
cc -std=c11 -Wall -Wextra -Werror -pedantic -I"$tmp/include" "$tmp/src/profiler.c" "$tmp/test_profiler.c" -o "$tmp/test"
if "$tmp/test"; then echo 'FAIL: cycle-accounting mutant escaped';exit 1;else echo 'PASS: cycle-accounting mutant detected';fi
