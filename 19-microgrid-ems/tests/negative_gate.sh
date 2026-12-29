#!/bin/sh
# Break one cost or constraint at a time and require a test to fail.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
exec "${PYTHON:-python3}" - "$root" <<'PY'
from pathlib import Path
import shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "microgrid_ems/dispatch.py").read_text()
mutants = {
    "battery disabled": ("battery_power_kw: float = 100.0", "battery_power_kw: float = 0.0"),
    "no diesel start cost": ("objective[diesel_start] = config.diesel_start_cost", "pass"),
    "diesel starts not counted": ("add_constraint(start_terms, lower_bound=0.0)", "pass"),
    "no diesel hourly cost": ("objective[diesel_on] = config.diesel_fixed_cost_per_hour", "pass"),
    "no diesel fuel cost": ("objective[diesel] = config.diesel_fuel_cost_per_kwh", "pass"),
    "no charging wear cost": ("objective[charge] = config.battery_throughput_cost_per_kwh", "pass"),
    "no discharging wear cost": ("objective[discharge] = config.battery_throughput_cost_per_kwh", "pass"),
    "tariff ignored": ("objective[grid] = inputs.grid_price_per_kwh", "objective[grid] = 0.2"),
    "grid limit ignored": ("upper[grid] = config.grid_import_max_kw", "pass"),
    "lossless charging": ("-config.charge_efficiency", "-1.0"),
    "battery may end empty": ("lower[soc.stop - 1] = upper[soc.stop - 1] = (\n        config.initial_soc_fraction * config.battery_energy_kwh)", "pass"),
}
with tempfile.TemporaryDirectory() as tmp:
    for folder in ("microgrid_ems", "tests"):
        shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
    def run(text):
        (Path(tmp) / "microgrid_ems/dispatch.py").write_text(text)
        return subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests"],
                              cwd=tmp, capture_output=True, text=True)
    if run(source).returncode:
        sys.exit("FAIL: tests fail before any mutation")
    for name, (old, new) in mutants.items():
        assert source.count(old) == 1, name
        result = run(source.replace(old, new))
        if result.returncode != 1 or "AssertionError" not in result.stdout + result.stderr and "assert" not in result.stdout:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}")
        print("CAUGHT", name)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
