#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "buck_control/model.py").read_text()
mutants = {
    'current never fed back': ('gain * (config.current_sense_gain_v_per_a * sampling * current - kr * output)',
        '0.0 * current'),
    'first crossing reported instead of the worst': ('worst_gain = min(gain_crossings, key=lambda c: c[1], default=(None, None))',
        'worst_gain = gain_crossings[0]'),
    'sampling once per cycle ignored': ('1.0 - s * period / 2.0 + (s * period / np.pi) ** 2',
        '1.0'),
    'added ramp left out of the gain': ('(sense * (rise + added))',
        '(sense * rise)'),
    'ramp slopes swapped': ('(fall - rise) / 2.0',
        '(rise - fall) / 2.0'),
    'added ramp never applied': ('- ramp * (j + 1) * dt',
        '- 0.0 * dt'),
    'inductor resistance ignored': ('-(from_i + config.inductor_dcr_ohm)',
        '-from_i'),
    'capacitor resistance ignored': ('from_i = config.capacitor_esr_ohm *',
        'from_i = 0.0 *'),
    'load step has the wrong sign': ('[-from_v / config.capacitance_f]',
        '[from_v / config.capacitance_f]'),
    'integral reversed': ('config.pi_ki_v_per_v_s / s)',
        'config.pi_ki_v_per_v_s / -s)'),
    'compensator pole ignored': ('/ (1.0 + frequency * 1j / config.compensator_pole_hz)',
        '/ 1.0'),
    'phase margin from the wrong side': ('float(180.0 + phase[i]',
        'float(180.0 - phase[i]'),
    'gain margin sign reversed': ('float(-20 * np.log10',
        'float(20 * np.log10'),
    'averaged step without current feedback': ('kr * c - sense * np.array([1.0, 0.0])',
        'kr * c'),
    'simulated controller ignores the load step': ('-model["D_load"], 1.0]\n    a[2]',
        '0.0, 0.0]\n    a[2]'),
    'switch never turns off early': ('if gap <= 0 or (j + 1) * dt >= on_time:',
        'if (j + 1) * dt >= on_time:'),
    'duty ignores the inductor': ('(self.output_voltage_v + self.inductor_dcr_ohm * self.load_current_a)',
        '(self.output_voltage_v)'),
    'missing setting accepted': ('            if not math.isfinite(value):',
        '            if False:'),
    'impossible duty accepted': ('if self.duty_ratio > 0.95:',
        'if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("buck_control", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "buck_control/model.py").write_text(text)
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
