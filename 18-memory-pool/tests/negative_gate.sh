#!/bin/sh
set -eu
repo_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
temporary_dir=$(mktemp -d)
trap 'rm -rf "$temporary_dir"' EXIT HUP INT TERM
compiler=${CC:-clang}
"$compiler" -std=c11 -Wall -Wextra -Werror -pedantic -O2 -DPOOL_MUTANT_ALWAYS_FIRST \
    -I"$repo_dir/include" "$repo_dir/src/memory_pool.c" \
    "$repo_dir/tests/test_pool.c" -o "$temporary_dir/mutant"
if "$temporary_dir/mutant" >"$temporary_dir/output.log" 2>&1; then
    echo "FAIL: uniqueness test survived the always-first-block mutant"
    exit 1
fi
if ! grep -F "CHECK failed" "$temporary_dir/output.log" | grep -F "blocks[index] != NULL" >/dev/null; then
    cat "$temporary_dir/output.log"
    echo "FAIL: mutant failed for an unexpected reason"
    exit 1
fi
printf '%s\n' "PASS: independent-block uniqueness test rejected the always-first-block mutant"
