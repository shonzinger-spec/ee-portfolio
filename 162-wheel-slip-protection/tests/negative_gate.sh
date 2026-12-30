#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "wsp/model.py").read_text()
mutants = {
    'torque cap ignored': ('target_torque = min(requested, cap)',
        'target_torque = requested'),
    'cut wheel cannot slow down': ('force = math.copysign(_adhesion(abs(creep), surface) * load, creep)',
        'force = min(_adhesion(abs(creep), surface) * load, torque / radius)'),
    'rail force ignores direction': ('force = math.copysign(_adhesion(abs(creep), surface) * load, creep)',
        'force = _adhesion(abs(creep), surface) * load'),
    'plant step not divided': ('parts = max(1, math.ceil(config.dt_s * stiffness / 0.4))',
        'parts = 1'),
    'wrong wheel inertia': ('(torque - force * radius) / config.wheel_inertia_kg_m2',
        '(torque - force * radius) / (3 * config.wheel_inertia_kg_m2)'),
    'wrong vehicle mass': ('vehicle += h * force / config.equivalent_vehicle_mass_kg',
        'vehicle += h * force / (2 * config.equivalent_vehicle_mass_kg)'),
    'no resume after a cut': ('                    cap = max(cap, config.resume_fraction * torque_at_slip)\n',
        ''),
    'cap never recovers': ('cap + config.recovery_rate_nm_s * config.dt_s',
        'cap'),
    'limiting never ends': ('                    limiting = False\n                    #',
        '                    pass\n                    #'),
    'slip threshold too low': ('sensed_slip > config.slip_trigger or',
        'sensed_slip > config.slip_trigger / 4 or'),
    'sensor filter bypassed': ('filtered_wheel += filter_alpha * (raw_w - filtered_wheel)',
        'filtered_wheel = config.wheel_radius_m * omega[k]'),
    'surface order ignored': ('sorted(config.surfaces, key=lambda surface: surface.start_s)',
        'list(config.surfaces)'),
    'no residual sliding grip': ('shape = surface.sliding_fraction + (1.0 - surface.sliding_fraction) * peak_shape',
        'shape = peak_shape'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("wsp", "tests", "examples"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "wsp/model.py").write_text(text)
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
