#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"; tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
cp -R "$here/rtl" "$here/tb" "$tmp/"
python - "$tmp/rtl/bch15_7_decoder.v" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text();needle='fixed_word[i]=~codeword_in[i]'
assert needle in s
p.write_text(s.replace(needle,'fixed_word[i]=codeword_in[i]',1))
PY
iverilog -g2012 -s tb_bch15_7_decoder -o "$tmp/sim" "$tmp/rtl/bch15_7_decoder.v" "$tmp/tb/tb_bch15_7_decoder.v"
if vvp "$tmp/sim"; then echo 'FAIL: correction-bypass mutant escaped';exit 1;else echo 'PASS: correction-bypass mutant detected';fi
