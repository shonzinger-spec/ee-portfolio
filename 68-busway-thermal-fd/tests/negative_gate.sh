#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "busway/model.py").read_text()
mutants = {
    'resistance constant': ('COPPER_ALPHA_PER_C = 0.00393',
        'COPPER_ALPHA_PER_C = 0.0'),
    'demand peak only on the first day': ('(time_s / 3600.0) % 24.0',
        'time_s / 3600.0'),
    'day starts cold': ('for n in range(-warm_up, steps + 1):',
        'for n in range(0, steps + 1):'),
    'one bar heated instead of three': ('heat_w_m = cfg.phase_conductors * current_a[i] ** 2',
        'heat_w_m = current_a[i] ** 2'),
    'sections carry only their own rack': ('running += node_loads_w[i]',
        'running = node_loads_w[i]'),
    'power factor ignored': ('cfg.voltage_ll_v * cfg.power_factor)',
        'cfg.voltage_ll_v)'),
    'no conduction along the bars': ('conduction = axial * (left',
        'conduction = 0 * axial * (left'),
    'heat leaks from the end': ('else temperature_c[n - 2]',
        'else ta'),
    'cooling half as strong': ('convection = ua * (ta - t)',
        'convection = 0.5 * ua * (ta - t)'),
    'airflow has no effect': ('h = 5.0 + 8.0 * math.sqrt(airflow)',
        'h = 5.0 + 8.0'),
    'radiation left out': ('h += cfg.emissivity * STEFAN',
        'h += 0 * STEFAN'),
    'radiation in the wrong temperature scale': ('hot, cool = t + 273.15, ta + 273.15',
        'hot, cool = t, ta'),
    'AC resistance left out': ('return cfg.ac_resistance_ratio *',
        'return'),
    'heat capacity wrong': ('COPPER_CP_J_KG_K = 385.0',
        'COPPER_CP_J_KG_K = 300.0'),
    'unstable step accepted': ('if diffusion_number + convection_number > 0.5:',
        'if False:'),
    'overheating ignored': ('x > HOTTEST_C for x',
        'False for x'),
    'peak position wrong': ('node_index * cfg.dx_m',
        'time_index * cfg.dx_m'),
    'rack in the wrong place': ('Rack((i + 0.5) * cfg.rack_spacing_m',
        'Rack(i * cfg.rack_spacing_m'),
    'missing setting accepted': ('            if not math.isfinite(getattr(self, field.name)):',
        '            if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("busway", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "busway/model.py").write_text(text)
        return subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-f", "-s", "tests"], cwd=tmp,
                              env={**os.environ, "PYTHONPATH": tmp}, capture_output=True, text=True)
result = run(source)
if result.returncode:
    sys.exit("FAIL: tests fail before any mutation\n" + result.stdout + result.stderr)
for name, (old, new) in mutants.items():
    assert source.count(old) == 1, name
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 1)) as pool:
    results = pool.map(lambda name: run(source.replace(*mutants[name])), mutants)
    for name, result in zip(mutants, results):
        if "FAIL:" not in result.stderr or "ERROR:" in result.stderr:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}{result.stderr}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
