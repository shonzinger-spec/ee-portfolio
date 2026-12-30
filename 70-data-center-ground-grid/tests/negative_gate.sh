#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "groundgrid/model.py").read_text()
mutants = {
    'fault duration ignored': ('root_t = math.sqrt(cfg.fault_duration_s)',
        'root_t = math.sqrt(0.5)'),
    '70 kg constant wrong': ('else 0.157',
        'else 0.150'),
    'averaged soil under the surface layer': ('else cfg.soil_layer_resistivity_ohm_m[0]\n',
        'else cfg.effective_soil_resistivity_ohm_m\n'),
    'potential doubled': ('total / (2 * math.pi * length)',
        'total / (math.pi * length)'),
    'depth ignored': ('+ depth ** 2) for',
        '+ 0.01) for'),
    'layers not averaged': ('weighted += rho * weight',
        'weighted += self.soil_layer_resistivity_ohm_m[0] * weight'),
    'decrement factor ignored': (' * cfg.decrement_factor',
        ''),
    'rods left out of the buried length': (' + self.rod_count * self.rod_length_m',
        ''),
    'rods along one edge': ('positions.append((2 * w + l - s, l))',
        'positions.append((2 * w + l - s, 0.0))'),
    'rods at grid depth': ('points.extend((x, y, h + (j + 0.5) * dl, dl) for j in range(n))',
        'points.extend((x, y, h, dl) for j in range(n))'),
    'step only along the axes': ('k * math.pi / 4), REACH_M * math.sin(k * math.pi / 4)',
        'k * math.pi / 2), REACH_M * math.sin(k * math.pi / 2)'),
    'step voltage missing': ('step = max(abs(potential(x + dx, y + dy) - local) for dx, dy in strides)',
        'step = 0.0'),
    'touch only inside the grid': ('if gap <= REACH_M + 1e-9 else None',
        'if gap <= 1e-9 else None'),
    'touch off the corners missed': ('+ [(gpr - min(gpr, potential(x, y)), x, y) for x, y in corners]',
        ''),
    'map stops short of the far edge': ('[size * k / inside for k in range(inside + 1)]',
        '[cfg.profile_step_m * k for k in range(int(size / cfg.profile_step_m) + 1)]'),
    'clipped points not counted': ('limited += local > gpr',
        'limited += 0'),
    'infinite settings accepted': ('if not all(math.isfinite(v) for v in numbers):',
        'if any(math.isnan(v) for v in numbers):'),
    'any fault duration accepted': ('if not 0.03 <= self.fault_duration_s <= 3.0:',
        'if self.fault_duration_s <= 0:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("groundgrid", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "groundgrid/model.py").write_text(text)
        return subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-f", "-s", "tests"], cwd=tmp,
                              env={**os.environ, "PYTHONPATH": tmp}, capture_output=True, text=True)
result = run(source)
if result.returncode:
    sys.exit("FAIL: tests fail before any mutation\n" + result.stdout + result.stderr)
for name, (old, new) in mutants.items():
    assert source.count(old) == 1, name
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 1)) as pool:
    results = pool.map(lambda name: run(source.replace(*mutants[name])), mutants)
    for name, result in zip(mutants, results):
        if "FAIL:" not in result.stderr or "ERROR:" in result.stderr:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}{result.stderr}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
