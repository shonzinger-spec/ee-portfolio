#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
out="$(mktemp -d)"; trap 'rm -rf "$out"' EXIT
cc -std=c11 -O1 -Wall -Wextra -Werror -pedantic -fsanitize=address,undefined -I"$root/include" "$root/src/ftl.c" "$root/tests/test_ftl.c" -o "$out/ftl_test"
"$out/ftl_test"
