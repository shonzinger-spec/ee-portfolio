#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "cooling_mpc.py").read_text()
mutants = {
    'fan heat not cooled': ('cooling_kw = it_kw + fan_kw',
        'cooling_kw = it_kw'),
    'fan power not cubic': ('plant.fan_rated_kw * fan_speed**3',
        'plant.fan_rated_kw * fan_speed'),
    'recirculation ignored': (' + plant.recirculation_fraction * rack_air_rise',
        ''),
    'temperature jumps at once': ('(1.0 - np.exp(-step_minutes / plant.rack_thermal_time_constant_min))',
        '1.0'),
    'free cooling uses the wrong side': ('chilled_water_c - (ambient_c + plant.economizer_approach_c)',
        '(ambient_c + plant.economizer_approach_c) - chilled_water_c'),
    'chiller serves the whole load': ('cooling_kw * chiller_share / cop',
        'cooling_kw / cop'),
    'efficiency limit removed': ('                  plant.chiller_min_cop, plant.chiller_max_cop)',
        '                  0.0, 1e9)'),
    'planner ignores the limit': ('return np.where(hottest > plant.inlet_limit_c - plant.planning_margin_c, np.inf, cost)',
        'return cost'),
    'no planning margin': ('plant.inlet_limit_c - plant.planning_margin_c, np',
        'plant.inlet_limit_c, np'),
    'looks only one step ahead': ('for k in range(1, len(forecast_rack_kw)):',
        'for k in range(0):'),
    'first setting must be held': ('np.where(np.eye(count, dtype=bool), 0.0, plant.setting_change_cost_kwh)',
        'np.where(np.eye(count, dtype=bool), 0.0, np.inf)'),
    'changing setting is free': ('cost = cost + np.where((water == current[0]) & (fan == current[1]), 0.0, plant.setting_change_cost_kwh)',
        'pass'),
    'no fallback to full cooling': ('        return float(water.min()), float(fan.max())',
        '        return float(water.max()), float(fan.min())'),
    'measured demand ignored': ('correction = scenario["it_kw_measured"] / scenario["forecast_rack_kw"][index - 1].sum()',
        'correction = 1.0'),
    'planner told the real demand': ('state, scenario["forecast_rack_kw"][index:end] * correction',
        'state, scenario["rack_kw"][index:end]'),
    'best fixed setting may overheat': ('if not summary["temperature_violation_steps"]:',
        'if True:'),
    'overheating not counted': ('max(0.0, max_inlet - plant.inlet_limit_c)',
        '0.0'),
    'missing setting accepted': ('        if not np.all(np.isfinite(value)):',
        '        if False:'),
    'negative margin accepted': ('        if getattr(plant, name) < 0:',
        '        if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("tests",):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "cooling_mpc.py").write_text(text)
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
