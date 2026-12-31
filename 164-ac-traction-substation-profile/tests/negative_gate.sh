#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "traction/model.py").read_text()
mutants = {
    'phase pairs swapped': ('"BC": (1, 2), "CA": (2, 0)',
        '"BC": (0, 1), "CA": (2, 0)'),
    'unbalance not from the negative sequence': ('v2 = (phase_voltage_v[0] + a*a*phase_voltage_v[1] + a*phase_voltage_v[2]) / 3',
        'v2 = (phase_voltage_v[0] + phase_voltage_v[1] + phase_voltage_v[2]) / 3'),
    'trains do not share the transformer': ('return transformer_ohm + line_ohm_per_km * shared_km',
        'return transformer_ohm * np.eye(len(x)) + line_ohm_per_km * shared_km'),
    'trains do not share the line': ('shared_km = np.where(same_side,',
        'shared_km = np.where(same_side & np.eye(len(x), dtype=bool),'),
    'opposite sides share the line': ('shared_km = np.where(same_side,',
        'shared_km = np.where(True,'),
    'shared line runs to the farther train': ('np.minimum(distance[:, None], distance[None, :])',
        'np.maximum(distance[:, None], distance[None, :])'),
    'reactive power dropped': ('1j * np.abs(power) *',
        '0j * np.abs(power) *'),
    'regeneration gives reactive power back': ('1j * np.abs(power) *',
        '1j * power *'),
    'current not conjugated': ('impedance_ohm @ np.conjugate(apparent / v)',
        'impedance_ohm @ (apparent / v)'),
    'parked train keeps drawing power': ('active = x <= config.track_length_km + 1e-9',
        'active = x >= 0'),
    'line losses left out': ('secondary * np.conjugate(amps.sum())',
        'volts @ np.conjugate(amps)'),
    'weak grid does not lower the train supply': ('config.traction_voltage_v * abs(grid[a] - grid[b]) / config.grid_line_voltage_v',
        'config.traction_voltage_v'),
    'nearest substation not used': ('np.argmin(np.abs(',
        'np.argmax(np.abs('),
    'grid current reversed': ('source_phases - config.grid_source',
        'source_phases + config.grid_source'),
    'substations on one phase pair overwrite each other': ('pair_loads.get(pair, 0j) + power',
        'power'),
    'low train voltage not flagged': ('(pantograph_v < config.minimum_train_voltage_v) | ',
        ''),
    'high train voltage not flagged': (' | (pantograph_v > config.maximum_train_voltage_v)',
        ''),
    'next segment starts late': ('if seg.start_s <= elapsed < seg.end_s:',
        'if seg.start_s < elapsed <= seg.end_s:'),
    'gap in the timetable accepted': ('if any(not math.isclose(a.end_s, b.start_s',
        'if False and any(not math.isclose(a.end_s, b.start_s'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("traction", "examples", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "traction/model.py").write_text(text)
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
