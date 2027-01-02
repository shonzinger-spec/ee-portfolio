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
    'every branch point has its own driver again': ('cts_htree/model.py', '            arrival_ps += buffer.intrinsic_delay_ps * own',
        '            arrival_ps += 0.0\n        if node != "root" and not buffer:\n            arrival_ps += design.driver_resistance_ohm * loads[node] * 1e-3\n        if buffer:\n            arrival_ps += buffer.intrinsic_delay_ps * own'),
    'wire capacitance counted fully at the far end': ('cts_htree/model.py', '(beyond + capacitance / 2) * 1e-3)',
        '(beyond + capacitance) * 1e-3)'),
    'clock source has no resistance': ('cts_htree/model.py', 'arrival_ps += design.driver_resistance_ohm * loads[node] * 1e-3\n        elif',
        'arrival_ps += 0.0\n        elif'),
    'load behind a buffer still counted': ('cts_htree/model.py', '(buffers[child].input_capacitance_ff if buffers[child] else loads[child])\n            for',
        'loads[child]\n            for'),
    'buffer input costs nothing': ('cts_htree/model.py', 'beyond = buffers[child].input_capacitance_ff if',
        'beyond = 0.0 if'),
    'buffer has no delay of its own': ('cts_htree/model.py', 'buffer.intrinsic_delay_ps * own + buffer.output',
        '0.0 * own + buffer.output'),
    'buffers placed on sinks': ('cts_htree/model.py', 'if data["kind"] == "hub" and n != "root" else None',
        'if n != "root" else None'),
    'skew measured from the average': ('cts_htree/model.py', '"skew_ps": max(values) - min(values)',
        '"skew_ps": max(values) - sum(values) / len(values)'),
    'buffer area doubled': ('cts_htree/model.py', 'sum(b.area_um2 for b',
        '2 * sum(b.area_um2 for b'),
    'branches joined halfway': ('cts_htree/model.py', 'to_a = ((delay_b - delay_a) / r + distance * (load_b + c * distance / 2)) / total if total else distance / 2',
        'to_a = distance / 2'),
    'no detour for an early branch': ('cts_htree/model.py', 'to_a, to_b = 0.0, reach(delay_a - delay_b, load_b)',
        'to_a, to_b = 0.0, distance'),
    'no detour for the other branch': ('cts_htree/model.py', 'to_a, to_b = reach(delay_b - delay_a, load_a), 0.0',
        'to_a, to_b = distance, 0.0'),
    'detour hidden': ('cts_htree/model.py', 'detour_um=max(0.0, length - direct)',
        'detour_um=0.0'),
    'branch point drawn in the wrong place': ('cts_htree/model.py', 'x_um=ax + math.copysign(x_part, bx - ax)',
        'x_um=ax - math.copysign(x_part, bx - ax)'),
    'tree split along the short side': ('cts_htree/model.py', 'axis = "x_um" if span_x >= span_y else "y_um"',
        'axis = "x_um" if span_x < span_y else "y_um"'),
    'straight-line wires': ('cts_htree/model.py', 'length = abs(x2 - x1) + abs(y2 - y1)',
        'length = math.hypot(x2 - x1, y2 - y1)'),
    'slowest tree chosen': ('cts_htree/model.py', 'result["objective"] < best["objective"]',
        'result["objective"] > best["objective"]'),
    'variation leaves wires alone': ('cts_htree/model.py', 'wires = {edge: (data["resistance_ohm"] * factor(), data["capacitance_ff"] * factor())',
        'wires = {edge: (data["resistance_ohm"], data["capacitance_ff"])'),
    'variation leaves buffers alone': ('cts_htree/model.py', 'strength = {n: (factor(), factor())',
        'strength = {n: (1.0, 1.0)'),
    'middle chip reported as the bad one': ('cts_htree/model.py', 'math.ceil(0.95 * chips) - 1',
        'math.ceil(0.5 * chips) - 1'),
    'fraction of a level accepted': ('cts_htree/model.py', 'isinstance(max_buffer_depth, bool) or not isinstance(max_buffer_depth, int) or',
        'False or'),
    'missing setting accepted': ('cts_htree/model.py', 'if any(not math.isfinite(v) or v <= 0 for v in vals):',
        'if any(v <= 0 for v in vals):'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("cts_htree", "tests"):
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
