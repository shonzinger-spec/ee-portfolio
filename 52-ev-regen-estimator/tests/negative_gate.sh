#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "evregen/model.py").read_text()
mutants = {
    'regeneration down to a standstill': ('most = min(fade[k] * brake_mech[k]',
        'most = min(brake_mech[k]'),
    'driving energy left out': ('(regen_dc[k] - drawn[k]) * h',
        'regen_dc[k] * h'),
    'accessories left out': (' + vcfg.accessory_power_kw * 1000',
        ''),
    'requested torque reported at the battery limit': ('torque[k] = _torque_for_power(charge_cap[k], omega, most, vcfg)',
        'torque[k] = most'),
    'battery limit ignored': ('if dc(most_nm) <= limit_w:',
        'if True:'),
    'motor torque limit ignored': ('                       vcfg.motor_max_regen_torque_nm, vcfg',
        '                       vcfg'),
    'motor power limit ignored': (', vcfg.motor_max_regen_power_kw * 1000 / omega)',
        ')'),
    'no taper near full charge': ('(0.98 - soc[k]) / 0.08',
        '(0.98 - soc[k]) / 0.0001'),
    'drag and rolling push the car': ('m_eff * accel + drag + rolling',
        'm_eff * accel - drag - rolling'),
    'drag ten times too large': ('drag = 0.5 *',
        'drag = 5 *'),
    'wrong speed conversion': ('MPH_TO_MPS = 0.44704',
        'MPH_TO_MPS = 0.514'),
    'gear ratio ignored': ('omega = step_v[k] / vcfg.wheel_radius_m * vcfg.gear_ratio',
        'omega = step_v[k] / vcfg.wheel_radius_m'),
    'rotating mass ignored': ('vcfg.mass_kg * (1 + vcfg.rotational_mass_fraction)',
        'vcfg.mass_kg'),
    'driveline loss ignored': ('brake_mech[k] * vcfg.driveline_efficiency / omega',
        'brake_mech[k] / omega'),
    'efficiency map ignored': ('return float(a * (1 - fs) + b * fs)',
        'return 0.9'),
    'traction loss ignored': ('np.maximum(wheel_power, 0.0) / vcfg.traction_efficiency',
        'np.maximum(wheel_power, 0.0)'),
    'recovery ratio uses the wrong energy': ('100 * recovered / gross if gross',
        '100 * kwh(regen_mech) / gross if gross'),
    'empty battery ignored': ('if soc[k + 1] < 0:',
        'if False:'),
    'invalid numbers accepted': ('if not all(np.isfinite(v) for v in vars(self).values() if not isinstance(v, tuple)):',
        'if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("evregen", "tests", "data"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "evregen/model.py").write_text(text)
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
