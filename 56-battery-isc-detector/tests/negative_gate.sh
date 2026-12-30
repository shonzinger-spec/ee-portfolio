#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "battery_isc/model.py").read_text()
mutants = {
    'alarm disabled': ('streak >= cfg.consecutive_samples',
        'False'),
    'one sample is enough': ('streak >= cfg.consecutive_samples',
        'streak >= 1'),
    'alarm does not latch': (' | (alarms[k - 1] if k else False)',
        ''),
    'leak estimate not required': ('conductance_outlier & (consensus_drop >= cfg.isc_voltage_consensus_drop_v)',
        '(consensus_drop >= 0.4 * cfg.isc_voltage_consensus_drop_v)'),
    'voltage loss not required': ('conductance_outlier & (consensus_drop >= cfg.isc_voltage_consensus_drop_v)',
        'conductance_outlier'),
    'capacity difference ignored': ('+ 1.2 * delivered_ah[:, None] / earlier_capacity',
        '+ 0 * earlier_capacity'),
    'capacity judged with the current estimate': ('lagged = np.searchsorted(time_s, time_s - cfg.capacity_lag_h * 3600.0,',
        'lagged = np.searchsorted(time_s, time_s,'),
    'missing reading poisons the filter': ('    use = np.isfinite(z)\n',
        '    use = np.ones(2, dtype=bool)\n'),
    'frozen voltage accepted': (' | (_run_length(repeated) >= limit)',
        ''),
    'missing voltage not reported': ('(_run_length(~np.isfinite(voltage)) >= limit) | ',
        ''),
    'implausible voltage accepted': ('voltage[~((voltage > 1.0) & (voltage < 5.0))] = np.nan',
        'pass'),
    'missing temperature not reported': ('temperature_fault = _run_length(~np.isfinite(temperature)) >= limit',
        'temperature_fault = np.zeros_like(temperature, dtype=bool)'),
    'missing reading resets the alarm count': ('np.where(usable[k], np.where(below_alarm[k], streak + 1, 0), streak)',
        'np.where(below_alarm[k], streak + 1, 0)'),
    'capacity Jacobian wrong': ('    F[0, 1] = (current_a',
        '    F[0, 1] = -(current_a'),
    'leak Jacobian removed': ('    F[0, 2] = -max(voltage, 0.0) * dt_s / (capacity * 3600.0)',
        '    F[0, 2] = 0.0'),
    'leak heating Jacobian removed': ('    F[3, 2] = max(voltage, 0.0)**2 * dt_s / cfg.thermal_capacity_j_per_k',
        '    F[3, 2] = 0.0'),
    'gap treated as one step': ('pieces = int(np.ceil(dt[k] / 60.0 - 1e-9))',
        'pieces = 1'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("battery_isc", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "battery_isc/model.py").write_text(text)
        return subprocess.run([sys.executable, "-B", "-m", "pytest", "-qx", "-p", "no:cacheprovider", "tests"], cwd=tmp,
                              env={**os.environ, "PYTHONPATH": tmp}, capture_output=True, text=True)
result = run(source)
if result.returncode:
    sys.exit("FAIL: tests fail before any mutation\n" + result.stdout + result.stderr)
for name, (old, new) in mutants.items():
    assert source.count(old) == 1, name
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
    results = pool.map(lambda name: run(source.replace(*mutants[name])), mutants)
    for name, result in zip(mutants, results):
        if result.returncode != 1 or "\nFAILED " not in result.stdout or "\nERROR " in result.stdout:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}{result.stderr}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
