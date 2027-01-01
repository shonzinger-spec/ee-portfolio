#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "dcpue/model.py").read_text()
mutants = {
    'return temperature ignored': ('share = (p.chw_return_c - tower_water',
        'share = (28.0 - tower_water'),
    'partial outside-air cooling not used': ('min(max(share, 0.0), 1.0)',
        'float(share >= 1)'),
    'heat exchanger perfect': ('- tower_water - p.hx_approach_c)',
        '- tower_water)'),
    'tower capacity falls with the cube of speed': ('p.tower_cell_capacity_kw * speed)',
        'p.tower_cell_capacity_kw * speed**3)'),
    'fan power not cubic': ('p.tower_fan_kw_per_cell * speed**3',
        'p.tower_fan_kw_per_cell * speed'),
    'tower approach has no lower limit': (', p.tower_min_approach_c)\n        if',
        ', 0.0)\n        if'),
    'tower approach has no upper limit': ('if approach > p.tower_max_approach_c or mechanical',
        'if mechanical'),
    'chiller water far too cold': ('plant.chw_supply_c - plant.evaporator_approach_c + 273.15',
        '6.0 + 273.15'),
    'condenser as cold as tower water': ('tower_water_c + plant.condenser_approach_c',
        'tower_water_c'),
    'part load ignored': ('(0.90 + 0.10 * plr)',
        '1.0'),
    'chillers may run nearly empty': ('mechanical = max(heat_load - economizer, smallest)',
        'mechanical = heat_load - economizer'),
    'chillers may be overloaded': (' or mechanical > chillers * p.chiller_capacity_kw + 1e-6 * heat_load',
        ''),
    'chiller heat not rejected': ('rejected, heat_load + chiller_kw + chw_pump',
        'rejected, heat_load + chw_pump'),
    'electrical losses missing from PUE': ('(it_load_kw + losses_kw + cooling_kw)',
        '(it_load_kw + cooling_kw)'),
    'electrical losses make no heat': ('heat_load = it_load_kw + losses_kw',
        'heat_load = it_load_kw'),
    'plan ignores switching': ('totals = cost[:, None] +',
        'totals = cost[:, None] + 0 *'),
    'plan traced back wrongly': ('index = int(back[k][index])',
        'index = 0'),
    'interval ignored': ('candidates[0]])\n    back = []',
        'candidates[0]])\n    interval_h = 1.0\n    back = []'),
    'comparison keeps the economizer': ('replace(p, economizer_enabled=False)',
        'p'),
    'wet bulb formula altered': ('0.00391838 * r**1.5',
        '0.0030 * r**1.5'),
    'missing setting accepted': ('            if not np.all(np.isfinite(getattr(self, field.name))):',
        '            if False:'),
    'negative setting accepted': ('            if getattr(self, name) < 0:',
        '            if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("dcpue", "data", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "dcpue/model.py").write_text(text)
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
