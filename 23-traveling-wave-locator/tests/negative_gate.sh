#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "fault_locator/line.py").read_text()
mutants = {
    'largest pulse instead of the first': ('first = int(np.argmax(magnitude >= max(DETECTION_SIGMA * noise, 1e-3 * highest)))',
        'first = int(np.argmax(magnitude))'),
    'noise reported as a fault': ('ratio < DETECTION_SIGMA:',
        'ratio < 0:'),
    'direct short overstated': ('(fault_resistance_ohm + z / 2) / 2',
        'fault_resistance_ohm'),
    'current not shared between directions': ('(fault_resistance_ohm + z / 2) / 2',
        '(fault_resistance_ohm + z / 2)'),
    'answer off the line accepted': ('if not 0.0 <= distance_km <= config.length_km:',
        'if False:'),
    'direction reversed': ('config.length_km / 2.0 + offset_m / 1000.0',
        'config.length_km / 2.0 - offset_m / 1000.0'),
    'clock correction reversed': ('arrival_b_s - clock_offset_correction_b_s',
        'arrival_b_s + clock_offset_correction_b_s'),
    'speed error not reported': ('float(abs(offset_m) * 0.01)',
        '0.0'),
    'no interpolation between samples': ('0.5 * (left - right) / curvature',
        '0.0 * (left - right) / curvature'),
    'negative pulses missed': ('np.abs(correlate(',
        '(correlate('),
    'offset not removed': ('values - np.median(values)',
        'values'),
    'attenuation ten times too strong': ('return 0.5 * (self.resistance',
        'return 5 * (self.resistance'),
    'terminal reflection ignored in the current': ('incident * (1 - config.terminal_reflection)',
        'incident'),
    'voltage sign of the reflection': ('incident * (1 + config.terminal_reflection) * z',
        'incident * (1 - config.terminal_reflection) * z'),
    'echo from the fault missing': ('(3 * distance_km, gamma * back)',
        '(3 * distance_km, 0.0)'),
    'echo from the other end misplaced': ('(other_km + length, gamma * through)',
        '(length, gamma * through)'),
    'short record accepted': ('if config.record_duration_s < last_first_arrival + 10 * config.pulse_sigma_s:',
        'if False:'),
    'invalid numbers accepted': ('if not all(np.isfinite(v) for v in vars(self).values()):',
        'if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("fault_locator", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "fault_locator/line.py").write_text(text)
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
