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
    'rail resistance depends on the grid': ('traction/model.py', '1000 / (c.rail_ohm_per_km * dx))',
        '25000 / (c.rail_ohm_per_km * 1000))'),
    'leak counted per node': ('traction/model.py', 'km / (2 * c.rail_insulation_ohm_km)',
        'np.full(nx, .0125) / (2 * c.rail_insulation_ohm_km)'),
    'end cells as large as the others': ('traction/model.py', 'np.r_[.5, np.ones(len(x) - 2), .5]',
        'np.ones(len(x))'),
    'steel to soil wrong': ('traction/model.py', 'km / c.rebar_soil_ohm_km)',
        '2 * km / c.rebar_soil_ohm_km)'),
    'steel resistance wrong': ('traction/model.py', '1000 / (c.rebar_ohm_per_km * dx)',
        '500 / (c.rebar_ohm_per_km * dx)'),
    'soil sheet wrong along the track': ('traction/model.py', 'sheet * self.strip_m[None, :] / dx',
        'sheet * self.strip_m[None, :] / dy'),
    'soil sheet wrong across the track': ('traction/model.py', 'sheet * self.cell_m[:, None] / dy',
        'sheet * self.cell_m[:, None] / dx'),
    'distant earth forgotten': ('traction/model.py', 'earth[self.soil] = np.outer(self.cell_m, self.strip_m) / c.soil_remote_earth_ohm_m2',
        'earth[self.soil] = 1e-12'),
    'one ground rod instead of two': ('traction/model.py', 'for bar in self.bars:\n                earth',
        'for bar in self.bars[:1]:\n                earth'),
    'train snapped to the nearest node': ('traction/model.py', 'out[i], out[i + 1] = 1 - (where - i), where - i',
        'out[i + round(where - i)] = 1.0'),
    'substations take nothing back': ('traction/model.py', ' - sum(i * net.spread(x) for x, i in zip(c.substations_km, drawn[k]))',
        ''),
    'all current from the first substation': ('traction/model.py', 'np.interp(x_km, substations_km, row) for row in',
        'float(row[0]) for row in'),
    'leak measured to one steel group': ('traction/model.py', 'rail - bars.mean(axis=2)',
        'rail - 2 * bars[:, :, 0]'),
    'steel current measured to the wrong soil': ('traction/model.py', 'soil[:, :, [0, -1]]',
        'soil[:, :, [1, 1]]'),
    'leak and return mixed up': ('traction/model.py', '"returning_current_a": np.maximum(-leak, 0)',
        '"returning_current_a": np.maximum(-leak, .0001)'),
    'current flowing back undoes the loss': ('traction/model.py', 'out = np.maximum(result["steel_to_soil_a_per_m"], 0)',
        'out = result["steel_to_soil_a_per_m"]'),
    'train leaves the track': ('traction/model.py', 'return min(length_km, max(0.0, self',
        'return (1 * max(0.0, self'),
    'train moves before it starts': ('traction/model.py', 'max(0.0, time_s - self.start_s)',
        'time_s'),
    'worn track no worse': ('traction/model.py', 'config.rail_insulation_ohm_km / 10)',
        'config.rail_insulation_ohm_km)'),
    'gap in the schedule accepted': ('traction/model.py', ' or not math.isclose(s.start_s, end, abs_tol=1e-9)',
        ''),
    'same substation twice accepted': ('traction/model.py', 'any(b <= a for a, b in zip(s, s[1:]))',
        'False'),
    'average over one kilometre only': ('traction/model.py', 'float(r["stray_current_a"][k] / config.length_km)',
        'float(r["stray_current_a"][k])'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("traction", "tests", "examples"):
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
