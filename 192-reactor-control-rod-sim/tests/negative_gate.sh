#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "reactor.py").read_text()
mutants = {
    'integrator winds up at full rod speed': ('if not (at_limit and error * velocity > 0):',
        'if True:'),
    'rod never rests': ('if abs(error) <= config.rest_band_pu:',
        'if False:'),
    'fuel feedback reversed': ('- config.fuel_feedback_per_k * fuel_delta_k',
        '+ config.fuel_feedback_per_k * fuel_delta_k'),
    'coolant feedback reversed': ('- config.coolant_feedback_per_k * coolant_delta_k',
        '+ config.coolant_feedback_per_k * coolant_delta_k'),
    'coolant ignores the fuel': ('config.fuel_coolant_coupling * (fuel_delta_k - coolant_delta_k)',
        'config.fuel_coolant_coupling * (-coolant_delta_k)'),
    'precursor constant wrong': ('0.0305, 0.111',
        '0.305, 0.111'),
    'design model feedback reversed': ('a[0, 7] = -config',
        'a[0, 7] = config'),
    'design model rod worth doubled': ('a[0, 9] = config',
        'a[0, 9] = 2 * config'),
    'target coolant temperature wrong': ('    ) / (config.fuel_coolant_coupling + 1.0)\n    required',
        '    )\n    required'),
    'stepper loses fractions': ('next_fraction = accumulated - requested_steps',
        'next_fraction = 0.0'),
    'rod faster than its limit': ('whole_steps = int(np.clip(requested_steps, -max_steps, max_steps))',
        'whole_steps = 3 * requested_steps'),
    'rod leaves its travel': ('np.clip(new_position, config.rod_min_pu, config.rod_max_pu)',
        'np.clip(new_position, -9.0, 9.0)'),
    'first row missing': ('        rows.append(_record(time_s, target, state, rod, config))\n',
        '        if k: rows.append(_record(time_s, target, state, rod, config))\n'),
    'target one step late': ('1.0 if k < event_index',
        '1.0 if k <= event_index'),
    'settling counted at the first touch': ('all(e <= 0.02 for e in error[i:])',
        'error[i] <= 0.02'),
    'peak reactivity hidden': ('max(abs(r["reactivity"]) for r in rows)',
        '0.001'),
    'invalid numbers accepted': ('        raise ValueError("all model parameters must be finite")',
        '        pass'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("tests",):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "reactor.py").write_text(text)
        return subprocess.run([sys.executable, "-B", "-m", "pytest", "-qx", "-p", "no:cacheprovider", "tests"], cwd=tmp,
                              env={**os.environ, "PYTHONPATH": tmp}, capture_output=True, text=True)
result = run(source)
if result.returncode:
    sys.exit("FAIL: tests fail before any mutation\n" + result.stdout + result.stderr)
for name, (old, new) in mutants.items():
    assert source.count(old) == 1, name
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 1)) as pool:
    results = pool.map(lambda name: run(source.replace(*mutants[name])), mutants)
    for name, result in zip(mutants, results):
        if result.returncode != 1 or "\nFAILED " not in result.stdout or "\nERROR " in result.stdout:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}{result.stderr}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
