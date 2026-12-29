#!/usr/bin/env bash
# Usage: run_tests.sh [verifier source]. The negative gate passes modified sources.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
source_file="${1:-$root/src/bootverify.c}"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
arch_flags=(-g)
if [[ "$(uname -s)" == Darwin ]]; then arch_flags+=(-arch "${OPENSSL_ARCH:-x86_64}"); fi
cc "${arch_flags[@]}" ${EXTRA_CFLAGS:-} -std=c11 -Wall -Wextra -Werror -pedantic -I"$root/include" \
  -DBOOTVERIFY_SOURCE="\"$source_file\"" "$root/tests/test_bootverify.c" \
  $(pkg-config --cflags --libs openssl) -o "$tmp/bootverify_test"
"$tmp/bootverify_test"
