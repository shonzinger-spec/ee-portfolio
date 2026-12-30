#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "battery_sizer.py").read_text()
mutants = {
    'only the last section checked': ('section_ends = sorted({step.time_s for step in steps[1:]} | {duration_s})',
        'section_ends = [duration_s]'),
    'margin left out': (' * config.design_margin_factor / config.initial_soc',
        ' / config.initial_soc'),
    'aging left out': ('correction = config.aging_factor * config',
        'correction = config'),
    'initial charge ignored': ('config.design_margin_factor / config.initial_soc',
        'config.design_margin_factor'),
    'short surges nearly free': ('return max(peukert_h, 1.0 / config.max_rate_a_per_ah)',
        'return peukert_h'),
    'rate effect ignored': ('(1.0 / config.peukert_exponent)',
        '1.0'),
    'candidate rounded down': ('if capacity >= required_rated',
        'if capacity >= 0.99 * required_rated'),
    'voltage check not used for selection': ('        if transient["voltage_screen_pass"]:\n',
        '        if True:\n'),
    'failed voltage check passes': ('bool(min_bus["bus_voltage_v"] >= config.cell_count * config.cell_min_voltage_v and soc > 0)',
        'True'),
    'empty battery passes': (' and soc > 0)',
        ')'),
    'resistance independent of size': ('* config.resistance_reference_ah / selected_capacity_ah)',
        ')'),
    'internal drop left out': ('battery_terminal_v = config.cell_count * cell_ocv - current * cell_r_total - polarization_v\n            bus',
        'battery_terminal_v = config.cell_count * cell_ocv - polarization_v\n            bus'),
    'polarization left out': ('polarization_target = current * polarization_r',
        'polarization_target = 0.0'),
    'cable drop left out': ('bus_target_v = battery_terminal_v - current * config.cable_resistance_ohm',
        'bus_target_v = battery_terminal_v'),
    'aged capacity ignored': ('effective_capacity_ah = selected_capacity_ah / (config.aging_factor * config.temperature_factor)',
        'effective_capacity_ah = selected_capacity_ah'),
    'factors below one accepted': ('if getattr(config, name) < 1:',
        'if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("tests",):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "battery_sizer.py").write_text(text)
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
