#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cc -std=c11 -Wall -Wextra -Werror -pedantic -I"$root/include" "$root/src/profiler.c" "$root/tests/test_profiler.c" -o /tmp/profiler_test
/tmp/profiler_test
