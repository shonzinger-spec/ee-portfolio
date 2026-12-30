#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "cccv_charger/simulation.py").read_text()
mutants = {
    'charge never ends': ('elif low_current_s >= config.cutoff_hold_s:',
        'elif False:'),
    'no hold time before ending': ('elif low_current_s >= config.cutoff_hold_s:',
        'elif low_current_s > 0:'),
    'start-up mistaken for the end': ('if in_cv and current < config.cutoff_current_a else',
        'if current < config.cutoff_current_a else'),
    'no overvoltage stop': ('if terminal_v > config.voltage_limit_v + config.overvoltage_margin_v:',
        'if False:'),
    'voltage loop ignored': ('reference = _clamp(voltage_request, 0.0, limit)\n\n',
        'reference = limit\n\n'),
    'voltage integral removed': ('voltage_integrator + config.voltage_ki * error_v * config.dt_s',
        'voltage_integrator'),
    'voltage integral winds up': ('        if in_cv:\n            voltage_integrator = _clamp(voltage_integrator + config.voltage_ki * error_v * config.dt_s, 0.0, limit)',
        '        voltage_integrator += config.voltage_ki * error_v * config.dt_s'),
    'current command not limited': ('command = 0.0 if stopped else _clamp(command_raw, 0.0, limit)',
        'command = 0.0 if stopped else command_raw'),
    'command stays on after a stop': ('command = 0.0 if stopped else ',
        'command = '),
    'voltage setting above the cell limit': ('if self.voltage_limit_v > self.cell_max_voltage_v:',
        'if False:'),
    'loop gain not checked': ('if self.voltage_kp * self.cell_resistance_ohm > 0.5:',
        'if False:'),
    'time step not checked': ('if self.dt_s > self.current_stage_tau_s / 2:',
        'if False:'),
    'charge counted twice': ('soc += current * config.dt_s',
        'soc += 2 * current * config.dt_s'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("cccv_charger", "tests", "data"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "cccv_charger/simulation.py").write_text(text)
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
