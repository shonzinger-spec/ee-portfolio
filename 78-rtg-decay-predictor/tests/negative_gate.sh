#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "rtg/model.py").read_text()
mutants = {
    'half-life doubled': ('return math.log(2) / self.pu238_half_life_years',
        'return math.log(2) / (2 * self.pu238_half_life_years)'),
    'wrong atomic mass': ('PU238_MOLAR_MASS_G_MOL = 238.0496',
        'PU238_MOLAR_MASS_G_MOL = 200.0'),
    'wrong curie': ('1 / 3.7e10',
        '1 / 3.0e10'),
    'heat does not follow activity': ('return self.initial_activity_bq * self.decay_energy_mev * JOULES_PER_MEV',
        'return 0.5677544670 * self.fuel_mass_kg * 1000'),
    'heat never decays': ('thermal_w = cfg.initial_thermal_power_w * decay_fraction',
        'thermal_w = cfg.initial_thermal_power_w'),
    'old square-root temperature law': ('delta_t = _solve_delta_t(thermal_w, year, cfg.thermal_conductance_w_per_k, cfg)',
        'delta_t = cfg.initial_delta_temperature_k * math.sqrt(decay_fraction)'),
    'heat carried by the current ignored': ('return 2 * electrical_w * hot_t / delta_t - electrical_w / 2',
        'return 0.0'),
    'half of the resistive heat not returned': ('hot_t / delta_t - electrical_w / 2',
        'hot_t / delta_t'),
    'Seebeck ageing ignored': ('* math.exp(-cfg.seebeck_drift_per_year * year)',
        ''),
    'resistance ageing ignored': ('* math.exp(cfg.resistance_drift_per_year * year)',
        ''),
    'Seebeck ignores temperature': ('return 1 + cfg.seebeck_temp_coeff_per_k * offset, ',
        'return 1.0, '),
    'resistance ignores temperature': (', 1 + cfg.resistance_temp_coeff_per_k * offset',
        ', 1.0'),
    'load not matched': ('voltage**2 / (4 * resistance)',
        'voltage**2 / (3 * resistance)'),
    'efficiency uses the starting heat': ('max_power_w / thermal_w,',
        'max_power_w / cfg.initial_thermal_power_w,'),
    'waste heat includes the output': ('thermal_w - max_power_w,',
        'thermal_w,'),
    'comparison without ageing still ages': ('replace(cfg, seebeck_drift_per_year=0.0, resistance_drift_per_year=0.0)',
        'cfg'),
    'last sample lost': ('math.ceil(cfg.mission_years / cfg.sample_interval_years - 1e-9)',
        'math.floor(cfg.mission_years / cfg.sample_interval_years + 1e-9)'),
    'impossible output accepted': ('if self.thermal_conductance_w_per_k <= 0:',
        'if False:'),
    'missing setting accepted': ('if not math.isfinite(getattr(self, item.name)):',
        'if False:'),
    'parts improve with age': ('            if getattr(self, name) < 0:',
        '            if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("rtg", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "rtg/model.py").write_text(text)
        return subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-f", "-s", "tests"], cwd=tmp,
                              env={**os.environ, "PYTHONPATH": tmp}, capture_output=True, text=True)
result = run(source)
if result.returncode:
    sys.exit("FAIL: tests fail before any mutation\n" + result.stdout + result.stderr)
for name, (old, new) in mutants.items():
    assert source.count(old) == 1, name
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 4)) as pool:
    results = pool.map(lambda name: run(source.replace(*mutants[name])), mutants)
    for name, result in zip(mutants, results):
        if "FAIL:" not in result.stderr or "ERROR:" in result.stderr:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}{result.stderr}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
