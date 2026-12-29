#!/bin/sh
# Each mutant must make a test assertion fail. A run that cannot start is an error here,
# not a detection.
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
for tool in iverilog vvp python3; do
  command -v "$tool" >/dev/null 2>&1 || { echo "ERROR: $tool not found" >&2; exit 1; }
done
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -R "$src/rtl" "$src/tmr" "$src/tests" "$tmp/"
cd "$tmp"
run_tests() { PYTHONPATH="$tmp" python3 -m unittest discover -s tests >"$tmp/log" 2>&1; }
run_tests || { cat "$tmp/log"; echo "ERROR: tests fail before any mutation" >&2; exit 1; }
mutant() {
  python3 - "$src/rtl/tmr_pipeline.v" "$tmp/rtl/tmr_pipeline.v" "$2" "$3" <<'PY'
from pathlib import Path
import sys
source, target, old, new = sys.argv[1:]
text = Path(source).read_text()
assert text.count(old) == 1, old
Path(target).write_text(text.replace(old, new))
PY
  if run_tests; then echo "ERROR: $1 mutant escaped" >&2; exit 1; fi
  if ! grep -q '^FAIL:' "$tmp/log" || grep -q '^ERROR:' "$tmp/log"; then
    cat "$tmp/log"; echo "ERROR: $1 mutant broke the run instead of failing a check" >&2; exit 1
  fi
  echo "PASS: $1 mutant rejected"
}
vote='(state_a & state_b) | (state_b & state_c) | (state_a & state_c)'
mutant "first-lane voter" "$vote" "state_a"
mutant "two-lane voter" "$vote" "(state_a & state_b)"
mutant "bit-15 voter" "$vote" "{state_a[15], 15'h7fff} & ($vote | 16'h8000)"
mutant "no feedback scrubbing" "feedback_state + data_d3" "state_out + data_d3"
mutant "short input delay" "data_d3 <= data_d2" "data_d3 <= data_d1"
