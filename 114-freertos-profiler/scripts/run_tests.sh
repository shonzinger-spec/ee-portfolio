#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
out="$(mktemp -d)"; trap 'rm -rf "$out"' EXIT
cc -std=c11 -g -Wall -Wextra -Werror -pedantic -fsanitize=address,undefined -fno-sanitize-recover=all -I"$root/include" "$root/src/profiler.c" "$root/tests/test_profiler.c" -o "$out/test"
"$out/test"
