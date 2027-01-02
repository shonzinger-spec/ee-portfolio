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
    'discharge losses forgotten': ('traction/model.py', 'power_kw / self.eta_discharge if',
        'power_kw if'),
    'charge losses forgotten': ('traction/model.py', 'else power_kw * self.eta_charge)',
        'else power_kw)'),
    'store may run empty': ('traction/model.py', 'max(0.0, energy_kwh - self.min_soc * self.capacity_kwh)',
        'max(0.0, energy_kwh)'),
    'store may be overfilled': ('traction/model.py', 'self.max_soc * self.capacity_kwh - energy_kwh',
        '1.5 * self.capacity_kwh - energy_kwh'),
    'discharge limit ignored': ('traction/model.py', 'give = min(self.discharge_kw,',
        'give = min(1e9,'),
    'charge limit ignored': ('traction/model.py', 'take = min(self.charge_kw,',
        'take = min(1e9,'),
    'filter depends on the time step': ('traction/model.py', '1 - math.exp(-config.dt_s / config.filter_s)',
        '1 / config.filter_s'),
    'battery follows the demand directly': ('traction/model.py', 'slow += weight * (p - slow)',
        'slow = p'),
    'capacitor not refilled': ('traction/model.py', 'battery.feasible(slow + refill,',
        'battery.feasible(slow,'),
    'capacitor refilled at the wrong speed': ('traction/model.py', '* 3600 / config.recovery_s',
        '* 1800 / config.recovery_s'),
    'capacitor rests at the wrong charge': ('traction/model.py', '(config.capacitor_rest_soc * capacitor',
        '(.6 * capacitor'),
    'battery does not step in for the capacitor': ('traction/model.py', 'p_battery = battery.feasible(p - p_cap, e_battery, hours)',
        'p_battery = battery.feasible(slow + refill, e_battery, hours)'),
    'battery alone is given more power': ('traction/model.py', 'p_alone = battery.feasible(p, e_alone, hours)',
        'p_alone = p'),
    'battery alone never empties': ('traction/model.py', 'e_alone = battery.after(p_alone, e_alone, hours)',
        'pass'),
    'unserved traction hidden': ('traction/model.py', '"traction_unserved_kwh": float(np.sum(np.maximum(rest, 0))',
        '"traction_unserved_kwh": float(np.sum(np.maximum(rest, 0) * 0)'),
    'lost braking energy hidden': ('traction/model.py', '"braking_energy_lost_kwh": float(np.sum(np.maximum(-rest, 0))',
        '"braking_energy_lost_kwh": float(np.sum(np.maximum(-rest, 0) * 0)'),
    'only discharge counted as use': ('traction/model.py', 'throughput = float(np.sum(np.abs(battery_kw)) * hours)',
        'throughput = float(np.sum(np.maximum(battery_kw, 0)) * hours)'),
    'small capacitor keeps its full power': ('traction/model.py', 'discharge_kw=config.capacitor.discharge_kw * share, charge_kw=config.capacitor.charge_kw * share',
        'discharge_kw=config.capacitor.discharge_kw, charge_kw=config.capacitor.charge_kw'),
    'losses with the wrong sign': ('traction/model.py', '"conversion_losses_kwh": -change -',
        '"conversion_losses_kwh": change -'),
    'duration rounded without warning': ('traction/model.py', 'or abs(count - round(count)) > 1e-6',
        ''),
    'coarse time step accepted': ('traction/model.py', 'if self.dt_s > self.filter_s / 4:',
        'if False:'),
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
