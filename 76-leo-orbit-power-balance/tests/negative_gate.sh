#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "orbit/model.py").read_text()
mutants = {
    'Sun angle ignores the orbit plane': ('* math.sin(delta_ra) +',
        '* math.cos(delta_ra) +'),
    'shadow too short': ('abs(phase - math.pi) <= half',
        'abs(phase - math.pi) <= 0.9 * half'),
    'shadow ignores the Sun angle': ('min(1.0, threshold / denom)',
        'min(1.0, threshold)'),
    'orbit plane never turns': ('days = time_s / 86400 if self.plane_drift else 0.0',
        'days = 0.0'),
    'orbit plane turns the wrong way': ('return (-1.5 * J2',
        'return (1.5 * J2'),
    'Sun stands still': ('self.node_drift_deg_per_day - SUN_DEG_PER_DAY',
        'self.node_drift_deg_per_day'),
    'panel angle ignored': (' * cfg.panel_incidence_cosine)',
        ')'),
    'panel ageing ignored': ('* (1 - cfg.array_degradation)',
        ''),
    'distance from the Sun ignored': ('/ cfg.solar_distance_au**2',
        ''),
    'battery charged past its limit': ('cfg.battery_capacity_wh * cfg.maximum_soc - energy_wh',
        'cfg.battery_capacity_wh - energy_wh'),
    'battery drained past its limit': ('energy_wh - cfg.battery_capacity_wh * cfg.minimum_soc',
        'energy_wh'),
    'radio load missing': ('phase < cfg.communications_duration_s else',
        'False else'),
    'charging power not limited': ('min(net_w, cfg.maximum_charge_w, room',
        'min(net_w, room'),
    'discharging power not limited': ('min(-net_w, cfg.maximum_discharge_w, stored',
        'min(-net_w, stored'),
    'charging loss ignored': ('accepted * cfg.charge_efficiency * hours, -accepted',
        'accepted * hours, -accepted'),
    'discharging loss applied backwards': ('delivered * hours / cfg.discharge_efficiency, delivered',
        'delivered * hours * cfg.discharge_efficiency, delivered'),
    'missing power hidden': ('unserved_wh += unserved * hours',
        'unserved_wh += 0.0'),
    'unused solar power hidden': ('unused_wh += unused * hours',
        'unused_wh += 0.0'),
    'one step too many': ('for n in range(total_steps):',
        'for n in range(total_steps + 1):'),
    'steps not split when sunlight changes': ('stop = min(end, changes[0])',
        'stop = end'),
    'lowest charge of an orbit wrong': ('row["minimum_soc"] = min(row["minimum_soc"], energy_wh / cfg.battery_capacity_wh,\n',
        'row["minimum_soc"] = max(0.0, energy_wh / cfg.battery_capacity_wh,\n'),
    'time of first shortfall missing': ('first_unserved_h = t / 3600',
        'pass'),
    'missing setting accepted': ('if not math.isfinite(getattr(self, item.name)):',
        'if False:'),
    'negative load accepted': ('            if getattr(self, name) < 0:',
        '            if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("orbit", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "orbit/model.py").write_text(text)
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
