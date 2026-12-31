#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "power_quality/harmonics.py").read_text()
mutants = {
    'line current missing root three': ('np.sqrt(3.0) * self.voltage_ll_v * self',
        'self.voltage_ll_v * self'),
    'peak reported as RMS': ('float(np.sqrt(2.0) * abs(spectrum',
        'float(2.0 * abs(spectrum'),
    'partial cycle accepted': ('abs(cycles - round(cycles)) > 1e-6',
        'False'),
    'chargers not staggered': ('2.0 * np.pi * group / config',
        '0.0 * group / config'),
    'high orders left out of the total': ('if 2 <= order <= 50)))',
        'if 2 <= order <= 11)))'),
    'TDD uses the fundamental': ('100.0 * distortion / maximum_demand_current_a',
        '100.0 * distortion / fundamental'),
    'wrong limit row at the boundary': ('if ratio < upper_bound:',
        'if ratio <= upper_bound:'),
    'fifth-harmonic limit too loose': ('(50.0, (7.0, 3.5',
        '(50.0, (9.0, 3.5'),
    'even orders treated as odd': ('limit *= 0.5',
        'limit *= 1.0'),
    '2014 even-order rule': ('if order in (2, 4, 6):\n            limit *= 0.5',
        'if order % 2 == 0:\n            limit *= 0.25'),
    'per-order failures hidden': ('all(row["pass"] for row in individual.values())',
        'True'),
    'capacitor size wrong': ('self.voltage_ll_v ** 2 * 2.0 * np.pi',
        'self.voltage_ll_v ** 2 / 3 * 2.0 * np.pi'),
    'grid reactance does not rise with order': ('1j * np.asarray(order) * np.sqrt',
        '1j * np.sqrt'),
    'filter and grid swapped': ('np.abs(branch / (source + branch))',
        'np.abs(source / (source + branch))'),
    'capacitor error ignored': ('design.capacitance_f * (1.0 + capacitance_error)',
        'design.capacitance_f'),
    'filter chosen for exact parts only': ('CAPACITANCE_ERRORS = (-0.20, -0.10, 0.0, 0.10)',
        'CAPACITANCE_ERRORS = (0.0,)'),
    'filter chosen for one grid strength': ('GRID_STRENGTHS = (0.5, 1.0, 2.0)',
        'GRID_STRENGTHS = (1.0,)'),
    'worst filter chosen': ('return min(designs, key',
        'return max(designs, key'),
    'missing setting accepted': ('raise ValueError("fleet and sampling settings must be finite")',
        'pass'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("power_quality", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "power_quality/harmonics.py").write_text(text)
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
