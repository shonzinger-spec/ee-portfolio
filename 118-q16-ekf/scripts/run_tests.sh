#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cc -std=c11 -Wall -Wextra -Werror -pedantic -I"$root/include" "$root/src/q16_ekf.c" "$root/tests/test_ekf.c" -o /tmp/q16_ekf_test
/tmp/q16_ekf_test
