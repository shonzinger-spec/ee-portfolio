#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
mutants = {
    'equal priority preempts': ('nvic_sim/model.py', 'irqs[n].preempt_priority < irqs[above].preempt_priority]',
        'irqs[n].preempt_priority <= irqs[above].preempt_priority]'),
    'subpriority ignored': ('nvic_sim/model.py', 'return irqs[name].preempt_priority, irqs[name].subpriority, irqs[name].vector',
        'return irqs[name].preempt_priority, 0, irqs[name].vector'),
    'highest vector first': ('nvic_sim/model.py', 'irqs[name].subpriority, irqs[name].vector',
        'irqs[name].subpriority, -irqs[name].vector'),
    'only the first wait measured': ('nvic_sim/model.py', 'result.max_latency[name] = max(result.max_latency.get(name, 0), wait)',
        'result.max_latency.setdefault(name, wait)'),
    'waiting requests served twice': ('nvic_sim/model.py', 'pending[name][1] += 1',
        'upcoming, pending[name][1] = upcoming, pending[name][1]'),
    'merged request restarts the wait': ('nvic_sim/model.py', 'pending[name][1] += 1',
        'pending[name] = [now, pending[name][1] + 1]'),
    'tail-chain one cycle short': ('nvic_sim/model.py', 'else config.tailchain_cycles, name)',
        'else max(1, config.tailchain_cycles - 1), name)'),
    'tail-chain as slow as an entry': ('nvic_sim/model.py', 'if how in ("entry", "preempt") else config.tailchain_cycles',
        'if how else 0'),
    'late window off by one': ('nvic_sim/model.py', 'until - now > window',
        'until - now >= window'),
    'late arrival never taken': ('nvic_sim/model.py', 'if better is not None and until - now > window:',
        'if False:'),
    'preempted handler starts again': ('nvic_sim/model.py', 'stack[-1]["left"] = until - now',
        'stack[-1]["left"] = irqs[stack[-1]["irq"]].handler_cycles'),
    'return takes no time': ('nvic_sim/model.py', 'begin("return", config.return_cycles, outer)',
        'begin("return", 1, outer)'),
    'return cannot be abandoned': ('nvic_sim/model.py', 'elif better is not None:  #',
        'elif False:  #'),
    'handler one cycle too long': ('nvic_sim/model.py', 'begin("handler", irqs[name].handler_cycles, name)',
        'begin("handler", irqs[name].handler_cycles + 1, name)'),
    'preemption miscounted': ('nvic_sim/model.py', 'result.preemptions += kind == "preempt"',
        'result.preemptions += bool(stack)'),
    'nested interrupt not tail-chained': ('nvic_sim/model.py', 'following = most_urgent(outer)',
        'following = None if stack else most_urgent(outer)'),
    'less urgent work before the interrupted handler': ('nvic_sim/model.py', 'following = most_urgent(outer)',
        'following = most_urgent()'),
    'empty handler accepted': ('nvic_sim/model.py', '_whole(irq.handler_cycles, f"{name}: handler_cycles", 1)',
        '_whole(irq.handler_cycles, f"{name}: handler_cycles", 0)'),
    'fractions accepted': ('nvic_sim/model.py', 'isinstance(value, bool) or not isinstance(value, int) or value < least',
        'value < least'),
    'same vector twice accepted': ('nvic_sim/model.py', 'if len({i.vector for i in config.irqs.values()}) != len(config.irqs):',
        'if False:'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("nvic_sim", "tests", "examples"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        if change:
            path, old, new = change
            text = (root / path).read_text()
            assert text.count(old) == 1, old
            (Path(tmp) / path).write_text(text.replace(old, new))
        return subprocess.run([sys.executable, "-B", "-m", "pytest", "-qx", "-p", "no:cacheprovider", "tests"], cwd=tmp,
                              env={**os.environ, "PYTHONPATH": tmp}, capture_output=True, text=True)
result = run()
if result.returncode:
    sys.exit("FAIL: tests fail before any mutation\n" + result.stdout + result.stderr)
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 4)) as pool:
    results = pool.map(lambda name: run(mutants[name]), mutants)
    for name, result in zip(mutants, results):
        if result.returncode != 1 or "\nFAILED " not in result.stdout or "\nERROR " in result.stdout:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}{result.stderr}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
