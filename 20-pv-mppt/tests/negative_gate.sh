#!/bin/sh
# Break one part of the model or trackers at a time and require a test to fail.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
exec "${PYTHON:-python3}" - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
mutants = {
    "conductance direction reversed": ("mppt.py", "if power_slope > slope_tolerance_a:\n        return 1", "if power_slope > slope_tolerance_a:\n        return -1"),
    "P&O never reverses": ("mppt.py", "        return -direction\n", "        return direction\n"),
    "scan never starts": ("mppt.py", "if abs(power_w - previous_power_w) <= self.trigger", "if True or abs(power_w - previous_power_w) <= self.trigger"),
    "scan keeps the last point": ("mppt.py", "if power_w > self.best_power:", "if True:"),
    "scan returns in one jump": ("mppt.py", "min(self.target + self.return_step_v, self.best_voltage)", "self.best_voltage"),
    "no bypass diode": ("pv.py", "    if residual(low) < 0.0:\n        return -config.bypass_drop_v\n", "    if residual(low) < 0.0:\n        return -50.0\n"),
    "series resistance ignored": ("pv.py", "voltage + current_a * config.series_resistance_ohm", "voltage"),
    "voltage capped at reference": ("pv.py", "high = 2.0 * config.open_circuit_voltage_v", "high = config.open_circuit_voltage_v + 1e-6"),
    "duty correction reversed": ("simulator.py", "error = v_pv - ref_voltage", "error = ref_voltage - v_pv"),
    "lossless converter": ("simulator.py", "* i_l * converter_config.efficiency", "* i_l"),
}
def check(item):
    name, edit = item
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("pv_mppt", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        if edit:
            path = Path(tmp) / "pv_mppt" / edit[0]
            text = path.read_text()
            assert text.count(edit[1]) == 1, name
            path.write_text(text.replace(edit[1], edit[2]))
        result = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests"],
                                cwd=tmp, capture_output=True, text=True)
        return name, result.returncode, result.stdout
with ThreadPoolExecutor(os.cpu_count()) as pool:
    results = list(pool.map(check, [("baseline", None), *mutants.items()]))
if results[0][1]:
    sys.exit("FAIL: tests fail before any mutation\n" + results[0][2])
for name, code, output in results[1:]:
    if code != 1:
        sys.exit(f"FAIL: mutant not caught by a test: {name}\n{output}")
    print("CAUGHT", name)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
