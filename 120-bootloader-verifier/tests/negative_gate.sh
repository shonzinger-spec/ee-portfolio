#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)";tmp="$(mktemp -d)";trap 'rm -rf "$tmp"' EXIT
cp -R "$root/include" "$root/src" "$root/tests/test_bootverify.c" "$tmp/"
python - "$tmp/src/bootverify.c" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text();needle='if(EVP_DigestVerify(ctx,sig,sig_len,header,sizeof header)!=1){status=BV_BAD_SIGNATURE;goto done;}'
assert needle in s
p.write_text(s.replace(needle,'(void)EVP_DigestVerify(ctx,sig,sig_len,header,sizeof header);',1))
PY
arch_flags=();if [[ "$(uname -s)" == Darwin ]];then arch_flags=(-arch "${OPENSSL_ARCH:-x86_64}");fi
cc "${arch_flags[@]}" -std=c11 -Wall -Wextra -Werror -pedantic -I"$tmp/include" "$tmp/src/bootverify.c" "$tmp/test_bootverify.c" $(pkg-config --cflags --libs openssl) -o "$tmp/test"
if "$tmp/test";then echo 'FAIL: signature-bypass mutant escaped';exit 1;else echo 'PASS: signature-bypass mutant detected';fi
