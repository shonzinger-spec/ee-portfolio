#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "solar/model.py").read_text()
mutants = {
    'search keeps stepping the wrong way': ('if previous is not None and measured_power < previous[1]:',
        'if previous is not None and (measured_power - previous[1]) * (operating_v - previous[0]) < 0:'),
    'voltage filter off': ('self.offset_v, self.offset_var = scalar_kalman_update(',
        '_ = scalar_kalman_update('),
    'voltage sensitivity reversed': ('(model(self.offset_v + 0.1) - model(self.offset_v - 0.1))',
        '(model(self.offset_v - 0.1) - model(self.offset_v + 0.1))'),
    'health sensitivity reversed': ('(model(self.degradation + eps) - model(self.degradation - eps))',
        '(model(self.degradation - eps) - model(self.degradation + eps))'),
    'health checked near the peak': ('operating_v = 0.5 * panel_voltage_limit(',
        'operating_v = 0.93 * panel_voltage_limit('),
    'health never rechecked': ('next_check_t = t, t + cfg.health_check_s',
        'next_check_t = t, math.inf'),
    'covariance never shrinks': ('max(1e-12, (1 - gain * sensitivity) * covariance)',
        'covariance'),
    'hidden aging used by the controller': ('operating_v = 0.5 * panel_voltage_limit(seen_light, estimator.degradation,',
        'operating_v = 0.5 * panel_voltage_limit(seen_light, true_deg,'),
    'light sensor error ignored': ('seen_light = irradiance * cfg.irradiance_sensor_gain',
        'seen_light = irradiance'),
    'stuck above the open-circuit voltage': ('                    direction = -1.0  # above',
        '                    pass  # above'),
    'distance ignored in aging': ('cfg.radiation_rate_per_year_at_1au / max(distance**2, 0.01)',
        'cfg.radiation_rate_per_year_at_1au'),
    'temperature coefficient reversed': ('* (1 + cfg.voltage_temp_coeff_per_c * (temperature_c - 25))',
        '* (1 - cfg.voltage_temp_coeff_per_c * (temperature_c - 25))'),
    'light does not change the voltage': ('               + a * math.log(max(g * (1 - degradation), 1e-9)))',
        '               )'),
    'tilt ignored': ('incidence = max(0.0, math.cos(rotation))',
        'incidence = 1.0'),
    'peak formula wrong': ('(u + math.log1p(u) - ratio)',
        '(u - ratio)'),
    'energy counted from the wrong voltage': ('collected_j += applied_v * true_current',
        'collected_j += operating_v * true_current * 1.01'),
    'estimate reported in the dark': ('        estimate: float | None = None\n',
        '        estimate: float | None = estimator.offset_v\n'),
    'invalid numbers accepted': ('if not all(math.isfinite(v) for v in vars(self).values() if not isinstance(v, str)):',
        'if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("solar", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "solar/model.py").write_text(text)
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
