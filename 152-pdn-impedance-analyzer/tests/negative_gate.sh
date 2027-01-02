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
    'inductance with the wrong sign': ('pdn/model.py', '1j * (w * inductance_h - 1 /',
        '1j * (-w * inductance_h - 1 /'),
    'mounting left out': ('pdn/model.py', 'c.esl_h + c.mount_loop_h',
        'c.esl_h'),
    'number of capacitors ignored': ('pdn/model.py', ', c.capacitance_f) / c.count',
        ', c.capacitance_f)'),
    'plane left out': ('pdn/model.py', 'network.plane_esr_ohm, network.plane_loop_h, network.plane_capacitance_f)',
        '1e9, 0.0, network.plane_capacitance_f)'),
    'regulator left out': ('pdn/model.py', 'if network.regulator_ohm is not None:\n        paths',
        'if False:\n        paths'),
    'paths in series': ('pdn/model.py', '1 / sum(1 / z for z in branches(network, np.asarray(f, dtype=float)).values())',
        'sum(branches(network, np.asarray(f, dtype=float)).values())'),
    'peaks compared with the next step only': ('pdn/model.py', 'find_peaks(db, prominence=network.peak_prominence_db)',
        'find_peaks(db, prominence=network.peak_prominence_db, wlen=3)'),
    'small ripples reported': ('pdn/model.py', 'prominence=network.peak_prominence_db)',
        'prominence=0.0)'),
    'peak left at the nearest step': ('pdn/model.py', 'at, value = math.exp(fine.x), -float(fine.fun)',
        'at, value = float(f[i]), float(size[i])'),
    'two sides swapped': ('pdn/model.py', '"inductive_side": min(flow, key=flow.get), "capacitive_side": max(flow, key=flow.get)',
        '"inductive_side": max(flow, key=flow.get), "capacitive_side": min(flow, key=flow.get)'),
    'peak over the target called good': ('pdn/model.py', 'value > network.target_impedance_ohm}',
        'value > 100 * network.target_impedance_ohm}'),
    'range ends at the nearest step': ('pdn/model.py', 'float(grid[0]) if start == 0 else edge(start - 1, start)',
        'float(grid[start])'),
    'narrow peak lost between steps': ('pdn/model.py', 'np.concatenate([f, [p["frequency_hz"] for p in peaks]])',
        'f'),
    'worst value is the first value': ('pdn/model.py', 'worst = start + int(np.argmax(size[start:stop]))',
        'worst = start'),
    'range at the end of the sweep lost': ('pdn/model.py', 'np.concatenate([[False], size > target, [False]])',
        'np.concatenate([[False], size[:-1] > target, [False], [False]])'),
    'target always met': ('pdn/model.py', 'not result["bands_over_target"]',
        'True'),
    'same name twice accepted': ('pdn/model.py', 'if len(set(names)) != len(names):',
        'if False:'),
    'half a capacitor accepted': ('pdn/model.py', 'not isinstance(self.count, int) or self.count < 1',
        'self.count < 1'),
    'missing value accepted': ('pdn/model.py', 'or not math.isfinite(value) or',
        'or'),
    '2 pi forgotten': ('pdn/model.py', 'w = 2 * np.pi * np',
        'w = np.pi * np'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("pdn", "tests", "examples"):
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
