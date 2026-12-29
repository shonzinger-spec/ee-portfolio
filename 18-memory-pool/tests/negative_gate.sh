#!/bin/sh
# Break one part of the allocator at a time and require a named check to fail.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
exec python3 - "$root" "${CC:-clang}" <<'PY'
from pathlib import Path
import subprocess, sys, tempfile
root, compiler = Path(sys.argv[1]), sys.argv[2]
source = (root / "src/memory_pool.c").read_text()
mutants = {
    # Reissues block 0 while it is still in use.
    "same block handed out twice": [("uint32_t index = g_free_head;", "uint32_t index = 0u;"),
        ("block->state != POOL_FREE_STATE) {\n        saturating_increment(&g_stats.detected_corruptions);\n        unlock_pool();\n        return NULL;", "false) {\n        return NULL;")],
    "guards not checked": [("block->head_guard[i] != POOL_GUARD_VALUE || block->tail_guard[i] != POOL_GUARD_VALUE", "false")],
    "tail guard not checked": [(" || block->tail_guard[i] != POOL_GUARD_VALUE", "")],
    "damaged state called double free": [("block->state != POOL_USED_STATE && block->state != POOL_FREE_STATE", "false"),
        ("} else if (block->state == POOL_FREE_STATE) {\n        saturating_increment(&g_stats.invalid_frees)", "} else if (block->state != POOL_USED_STATE) {\n        saturating_increment(&g_stats.invalid_frees)")],
    "double free accepted": [("} else if (block->state == POOL_FREE_STATE) {\n        saturating_increment(&g_stats.invalid_frees)", "} else if (false) {\n        saturating_increment(&g_stats.invalid_frees)")],
    "block not cleared on free": [("        memset(block->payload, 0, sizeof(block->payload));\n        block->state = POOL_FREE_STATE;", "        block->state = POOL_FREE_STATE;")],
    "block not cleared on allocation": [("    memset(block->payload, 0, sizeof(block->payload));\n    --g_stats", "    --g_stats")],
    "no lock": [("while (atomic_flag_test_and_set_explicit(&g_lock, memory_order_acquire))", "while (false)")],
    "high-water mark not kept": [("g_stats.high_water_blocks = g_stats.used_blocks;", ";")],
}
with tempfile.TemporaryDirectory() as tmp:
    def run(text):
        (Path(tmp) / "pool.c").write_text(text)
        exe = str(Path(tmp) / "pool")
        subprocess.run([compiler, "-std=c11", "-w", "-O2", "-pthread", f"-I{root/'include'}", f"{tmp}/pool.c",
                        str(root / "tests/test_pool.c"), "-o", exe], check=True)
        try:
            return subprocess.run([exe], capture_output=True, text=True, timeout=30)
        except subprocess.TimeoutExpired:
            sys.exit("FAIL: test run timed out")
    if run(source).returncode:
        sys.exit("FAIL: tests fail before any mutation")
    for name, edits in mutants.items():
        text = source
        for old, new in edits:
            assert text.count(old) == 1, (name, old)
            text = text.replace(old, new)
        result = run(text)
        if result.returncode != 1 or "CHECK failed" not in result.stderr:
            sys.exit(f"FAIL: mutant not caught by a check: {name}\n{result.stderr}")
        print(f"CAUGHT {name}: {result.stderr.split(': ', 1)[1].strip().splitlines()[0]}")
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
