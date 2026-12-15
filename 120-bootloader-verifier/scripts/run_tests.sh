#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
arch_flags=()
if [[ "$(uname -s)" == Darwin ]]; then arch_flags=(-arch "${OPENSSL_ARCH:-x86_64}"); fi
cc "${arch_flags[@]}" -std=c11 -Wall -Wextra -Werror -pedantic -I"$root/include" "$root/src/bootverify.c" "$root/tests/test_bootverify.c" $(pkg-config --cflags --libs openssl) -o /tmp/bootverify_test
/tmp/bootverify_test
