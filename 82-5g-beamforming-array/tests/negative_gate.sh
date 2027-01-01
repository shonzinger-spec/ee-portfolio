#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "arraybeam/model.py").read_text()
mutants = {
    'phases reversed': ('phase_deg = -360.0 * (position_m / wavelength)',
        'phase_deg = 360.0 * (position_m / wavelength)'),
    'phase not rounded to a setting': ('round((phase_deg % 360.0) / step) % levels',
        '((phase_deg % 360.0) / step) % levels'),
    'phase always rounded down': ('round((phase_deg % 360.0) / step)',
        'int((phase_deg % 360.0) / step)'),
    'wrong phase step': ('return 360.0 / (1 << self.phase_bits)',
        'return 360.0 / self.phase_bits'),
    'direction around the array ignored': ('* math.cos(math.radians(azimuth_deg))',
        ''),
    'field reported as power': ('abs(field / cfg.elements) ** 2',
        'abs(field / cfg.elements)'),
    'pattern uses unrounded phases': ('excitation_phase = math.radians(p.quantized_phase_deg)',
        'excitation_phase = math.radians(p.continuous_phase_deg)'),
    'summary uses unrounded phases': ('math.radians(p.quantized_phase_deg)) for p in phases]',
        'math.radians(p.continuous_phase_deg)) for p in phases]'),
    'delay ignores the angle': ('delay = position_m * scan_sine / C_M_S',
        'delay = position_m / C_M_S'),
    'copies of the beam missed': ('if abs(u) <= 1.0]',
        'if abs(u) <= 0.5]'),
    'copies spaced wrongly': ('period = 1.0 / cfg.spacing_wavelengths',
        'period = 0.5 / cfg.spacing_wavelengths'),
    'no warning for an equal beam': ('elif other_db > -0.5:',
        'elif other_db > 0.5:'),
    'no warning for a strong second beam': ('elif other_db > -10.0 and',
        'elif other_db > -5.0 and'),
    'width measured at quarter power': ('main_u, -1, step, main_power / 2.0',
        'main_u, -1, step, main_power / 4.0'),
    'width claimed past the end of the array': ('            return None\n',
        '            return outside\n'),
    'strongest other lobe hidden': ('others = [g for g in grid if abs(g[0] - u0) > null_width_u]',
        'others = [g for g in grid if abs(g[0] - u0) > 4 * null_width_u]'),
    'level uses the wrong logarithm': ('other_db = 10.0 * math.log10',
        'other_db = 20.0 * math.log10'),
    'rounding loss hidden': ('steering_power = power_at(u0)',
        'steering_power = 1.0'),
    'fractions of an element accepted': ('isinstance(v, bool) or not isinstance(v, int)',
        'False'),
    'endless sweep step accepted': ('not 0 < self.sweep_step_deg <= 10',
        'self.sweep_step_deg <= 0'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("arraybeam", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "arraybeam/model.py").write_text(text)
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
