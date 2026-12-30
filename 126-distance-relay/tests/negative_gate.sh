#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "distance_relay/model.py").read_text()
mutants = {
    'no zone operates': ('return abs(z - center) <= radius + tolerance * max(1.0, radius)',
        'return False'),
    'zones not directional': ('return abs(z - center) <= radius + tolerance * max(1.0, radius)',
        'return abs(z) <= abs(reach)'),
    'reach too long': ('return abs(z - center) <= radius +',
        'return abs(z - center) <= 1.05 * radius +'),
    'unsettled phasor may trip': ('        if not settled[idx]:',
        '        if False:'),
    'distortion blocks trips forever': (' or unsettled_for > cfg.samples_per_cycle',
        ''),
    'settling wait too short': ('unsettled_for > cfg.samples_per_cycle',
        'unsettled_for > cfg.samples_per_cycle // 4'),
    'unsettled phasor resets the timers': ('            pickup[idx] = pickup[idx - 1]\n',
        '            pickup_since = dict.fromkeys(pickup_since)\n'),
    'timers never reset': ('                pickup_since[zone.number] = None\n                continue',
        '                continue'),
    'only the innermost timer runs': ('            if not mho_contains(impedance[idx], zone.reach_ohms):',
        '            if classify_zone(impedance[idx], cfg) != zone.number:'),
    'delays ignored': ('+ 1e-12 >= zone.delay_s',
        '+ 1e-12 >= 0'),
    'no minimum current': ('        if abs(i_ph[idx, 0]) < cfg.min_current_a_rms:',
        '        if False:'),
    'phasor scale wrong': ('scale = np.sqrt(2) / n',
        'scale = 2 / n'),
    'phasor angle reference wrong': ('out[end] = relative_phasor * np.exp(-1j * start_phase)',
        'out[end] = relative_phasor'),
    'zone 1 may be slower than zone 2': ('if not delays[0] <= delays[1] <= delays[2]:',
        'if False:'),
    'backward reach accepted': ('if self.reach_ohms.real < 0 or self.reach_ohms.imag <= 0:',
        'if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("distance_relay", "tests", "examples"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "distance_relay/model.py").write_text(text)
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
