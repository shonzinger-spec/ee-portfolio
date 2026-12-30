#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "fall_fsm/detector.py").read_text()
mutants = {
    'no time limit for the impact': ('            elif idx - fall_index >= samples(config.impact_window_s):',
        '            elif False:'),
    'no time limit after the impact': (' or idx - impact_index >= samples(config.post_impact_window_s):',
        ':'),
    'getting up does not cancel': ('            elif upright >= samples(config.upright_hold_s) or idx',
        '            elif idx'),
    'low-g time ignored': ('if low_g >= samples(config.freefall_min_s):',
        'if low_g >= 1:'),
    'low-g level too high': ('magnitude_g[idx] < config.freefall_g',
        'magnitude_g[idx] < 1.2'),
    'impact magnitude ignored': ('magnitude_g[idx] >= config.impact_g or ',
        ''),
    'impact jerk ignored': (' or jerk_g_s[idx] >= config.jerk_g_s)',
        ')'),
    'anything counts as an impact': ('(magnitude_g[idx] >= config.impact_g or jerk_g_s[idx] >= config.jerk_g_s)',
        'True'),
    'posture ignored': ('angle >= config.orientation_change_deg and',
        'True and'),
    'rotation ignored': ('gyro_mag[idx] <= config.immobile_gyro_dps and',
        'True and'),
    'shaking ignored': ('float(np.var(magnitude_g[recent])) <= config.variance_limit_g**2)',
        'True)'),
    'no hold time': ('if idx - hold >= impact_index and np.mean(still[considered]) >= config.still_fraction:',
        'if still[idx]:'),
    'one twitch resets': ('>= config.still_fraction:',
        '>= 1:'),
    'missing data counts as still': ('still[idx] = (not missing[idx] and',
        'still[idx] = (True and'),
    'one missing reading spoils the reference': ('                before = before[~missing[before]]\n',
        '                acc[missing] = np.nan\n'),
    'fixed reference from switch-on': ('reference = np.mean(acc[before], axis=0)',
        'reference = np.mean(acc[:samples(1.0)], axis=0)'),
    'lost sensor not reported': ('sensor_fault[idx] = lost >= samples(config.sensor_loss_s)',
        'sensor_fault[idx] = False'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("fall_fsm", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "fall_fsm/detector.py").write_text(text)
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
