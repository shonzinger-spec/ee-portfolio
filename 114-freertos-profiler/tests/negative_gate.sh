#!/usr/bin/env bash
# Break one rule at a time and require a test check to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "src/profiler.c").read_text()
mutants = {
    'running task missing from the report': ('  prof_update(p);\n  enter(p);\n  elapsed',
        '  enter(p);\n  elapsed'),
    'long runs lose whole counter turns': ('  enter(p);\n  account(p);\n  leave(p);',
        '  (void)account;'),
    'only the last run counted': ('s->total_cycles += passed;',
        's->total_cycles = passed;'),
    'longest run is the latest': ('if (s->slice_cycles > s->max_slice_cycles) ',
        ''),
    'runs not separated': ('p->tasks[p->current].slice_cycles = 0;',
        ''),
    'switching time given to the next task': ('  p->current = PROF_SWITCHING;\n}',
        '}'),
    'missing switch-out not made up for': ('  prof_switch_out(p);\n  p->current = find_task(p, id);',
        '  if (p->current == PROF_SWITCHING) account(p);\n  p->current = find_task(p, id);'),
    'unregistered time lost': ('p->unregistered_cycles += passed;',
        ';'),
    'elapsed time lost': ('p->elapsed_cycles += passed;',
        'p->elapsed_cycles = passed;'),
    'guard partly checked': ('i < PROF_STACK_GUARD_BYTES; i++)\n    if (stack[i]',
        'i < PROF_STACK_GUARD_BYTES - 1; i++)\n    if (stack[i]'),
    'guard counted as free': ('  n -= PROF_STACK_GUARD_BYTES;\n',
        ''),
    'alarm switches itself off': ('{ s->overflow = true; n = 0; }',
        '{ s->overflow = true; n = 0; } else s->overflow = false;'),
    'free space can grow again': ('if (n < s->min_free_bytes) s->min',
        's->min'),
    'stack not sampled for the report': ('    sample(&p->tasks[i]);\n    enter',
        '    enter'),
    'unfilled stack accepted': ('|| !guard_intact(d->stack)',
        ''),
    'same task registered twice': ('find_task(p, d->id) >= 0 || ',
        ''),
    'removed task still found': ('p->tasks[i].active && p->tasks[i].id == id',
        'p->tasks[i].id == id'),
    'removed task keeps getting time': ('  if (p->current == i) p->current = PROF_UNREGISTERED;\n',
        ''),
    'lines cut off when full': ('> PROF_UART_CAPACITY - 1u - used)',
        '> PROF_UART_CAPACITY + 200u - used)'),
    'lost lines not counted': ('q->dropped += (uint32_t)length;',
        ''),
    'comma in a name splits the column': ("s.name[k] == ',' || ",
        ''),
    'long name not cut': ('k < PROF_NAME_CHARS && s.name[k]',
        's.name[k] && k < 32'),
    'lock not released': ('  p->tasks[i].active = false;\n  if (p->current == i) p->current = PROF_UNREGISTERED;\n  leave(p);',
        '  p->tasks[i].active = false;\n  if (p->current == i) p->current = PROF_UNREGISTERED;'),
    'share overflows after a long time': ('while (whole > UINT64_MAX / 1000u) { part >>= 1; whole >>= 1; }',
        ''),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("src", "include", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder)
        (Path(tmp) / "src/profiler.c").write_text(text)
        build = subprocess.run(["cc", "-std=c11", "-O2", "-Iinclude", "src/profiler.c", "tests/test_profiler.c", "-o", "t"], cwd=tmp, capture_output=True, text=True)
        if build.returncode:
            sys.exit("FAIL: does not compile\n" + build.stderr)
        return subprocess.run(["./t"], cwd=tmp, capture_output=True, text=True, timeout=120)
if run(source).returncode:
    sys.exit("FAIL: tests fail before any mutation")
for name, (old, new) in mutants.items():
    assert source.count(old) == 1, name
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
    for name, result in zip(mutants, pool.map(lambda m: run(source.replace(*m)), mutants.values())):
        if result.returncode != 1 or "FAIL line" not in result.stdout:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}{result.stderr}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
