#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "fmcw/model.py").read_text()
mutants = {
    'closing speed reversed': ('doppler_hz = 2.0 * target.closing_velocity_m_s',
        'doppler_hz = -2.0 * target.closing_velocity_m_s'),
    'range resolution doubled': ('return C_M_S / (2.0 * self.bandwidth_hz)',
        'return C_M_S / self.bandwidth_hz'),
    'speed step doubled': ('self.wavelength_m / (2.0 * self.chirps',
        'self.wavelength_m / (1.0 * self.chirps'),
    'no window within a sweep': ('sample * fast_win[i] for i, sample',
        'sample for i, sample'),
    'no window between sweeps': ('range_ffts[chirp][rbin] * slow_win[chirp]',
        'range_ffts[chirp][rbin]'),
    'level not scaled': ('/ max(coherent_gain, 1e-30)',
        '/ 16000.0'),
    'noise level wrong': ('sigma = cfg.noise_std / math.sqrt(2.0)',
        'sigma = cfg.noise_std'),
    'threshold follows the strongest echo again': ('threshold = max(threshold, 1e-9 * maximum)',
        'threshold = 0.12 * maximum'),
    'threshold too low': ('math.log(cells / cfg.false_alarms_per_map)',
        'math.log(1 / cfg.false_alarms_per_map)'),
    'noise taken from the average': ('powers[len(powers) // 2] / math.log(2.0)',
        'sum(powers) / len(powers)'),
    'median not converted to an average': ('powers[len(powers) // 2] / math.log(2.0)',
        'powers[len(powers) // 2]'),
    'spill from strong echoes counted as targets': ('if value < 2.0 * spilled:',
        'if False:'),
    'spill hides real targets': ('return 1.0 / (math.pi * distance * (distance**2 - 1.0))',
        'return 1.0 / (math.pi * distance)'),
    'no measurement between cells': ('return shift if above >= below else -shift',
        'return 0.0'),
    'offset to the wrong side': ('return shift if above >= below else -shift',
        'return -shift if above >= below else shift'),
    'level not corrected between cells': ('level = value / (_spill(r - fine_r) * _spill(d - fine_d))',
        'level = value'),
    'speed does not fold': ('return (velocity_m_s + span / 2.0) % span - span / 2.0',
        'return velocity_m_s'),
    'lost target reported as found': ('< cfg.range_resolution_m and',
        '< 1e9 and'),
    'folded speed not reported': ('"velocity_folded": abs(shown - target.closing_velocity_m_s) > 1e-9',
        '"velocity_folded": False'),
    'missing setting accepted': ('if not all(math.isfinite(x) for x in scalars):',
        'if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("fmcw", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "fmcw/model.py").write_text(text)
        return subprocess.run([sys.executable, "-B", "-m", "pytest", "-qx", "-p", "no:cacheprovider", "tests"], cwd=tmp,
                              env={**os.environ, "PYTHONPATH": tmp}, capture_output=True, text=True)
result = run(source)
if result.returncode:
    sys.exit("FAIL: tests fail before any mutation\n" + result.stdout + result.stderr)
for name, (old, new) in mutants.items():
    assert source.count(old) == 1, name
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 4)) as pool:
    results = pool.map(lambda name: run(source.replace(*mutants[name])), mutants)
    for name, result in zip(mutants, results):
        if result.returncode != 1 or "\nFAILED " not in result.stdout or "\nERROR " in result.stdout:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}{result.stderr}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
