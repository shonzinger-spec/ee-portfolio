#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "rf_smith/design.py").read_text()
mutants = {
    'substrate constant used instead of the effective one': ('in_air / math.sqrt(eeff), "epsilon',
        'in_air / math.sqrt(epsilon_r), "epsilon'),
    'field spreading ignored': ('shape = 6 +',
        'shape = 5 +'),
    'effective permittivity too simple': ('(1 + 10 / u) ** (-a * b)',
        '(1 + 10 / u) ** -0.4'),
    'wave speed wrong': ('C0 / math.sqrt(eeff)}',
        'C0 / eeff}'),
    'series inductor value wrong': ('"value_h": reactance / omega}',
        '"value_h": reactance / frequency_hz}'),
    'shunt capacitor value wrong': ('"value_f": susceptance / omega}',
        '"value_f": susceptance / frequency_hz}'),
    'parts swapped': ('    if susceptance > 0:\n        return {"type": "capacitor", "value_f": susceptance',
        '    if susceptance < 0:\n        return {"type": "capacitor", "value_f": -susceptance'),
    'half of the series-first matches missing': ('for middle in (-reach, reach):\n            candidates.append([("series"',
        'for middle in (reach,):\n            candidates.append([("series"'),
    'half of the shunt-first matches missing': ('for middle in (-reach, reach):\n            candidates.append([("shunt"',
        'for middle in (-reach,):\n            candidates.append([("shunt"'),
    'single-part matches missing': ('        solutions.setdefault(',
        '        if len(parts) == 1:\n            continue\n        solutions.setdefault('),
    'duplicates listed': ('*(f"{value:.9e}" for _, value in parts))',
        '*(f"{value:.9e}" for _, value in parts), len(solutions))'),
    'simplest match not first': ('key=lambda s: len(s["trajectory_ohm"])',
        'key=lambda s: -len(s["trajectory_ohm"])'),
    'target ignored': ('reach = math.sqrt(max(0.0, r * (target_ohm - r)))',
        'reach = math.sqrt(max(0.0, r * (50.0 - r)))'),
    'load does not change with frequency': ('z = r + 1j * (x * ratio if x >= 0 else x / ratio)',
        'z = r + 1j * x * np.ones_like(ratio)'),
    'capacitive load treated as inductive': ('(x * ratio if x >= 0 else x / ratio)',
        '(x * ratio)'),
    'part errors ignored': ('part[key] *= factor',
        'part[key] *= 1'),
    'only one direction of part error': ('(1 - tolerance, 1 + tolerance), repeat=2',
        '(1 - tolerance,), repeat=2'),
    'reflection formula wrong': ('return (z_ohm - reference_ohm) / (z_ohm + reference_ohm)',
        'return (z_ohm - reference_ohm) / (z_ohm + 2 * reference_ohm)'),
    'missing load accepted': ('math.isfinite(load_ohm.real) and math.isfinite(load_ohm.imag) and load_ohm.real > 0',
        'not load_ohm.real <= 0'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("rf_smith", "data", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "rf_smith/design.py").write_text(text)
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
