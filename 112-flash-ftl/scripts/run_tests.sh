#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cc -std=c11 -Wall -Wextra -Werror -pedantic -I"$root/include" "$root/src/ftl.c" "$root/tests/test_ftl.c" -o /tmp/ftl_test
/tmp/ftl_test
