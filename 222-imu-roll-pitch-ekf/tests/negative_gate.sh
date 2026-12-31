#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "imu_ekf/filter.py").read_text()
mutants = {
    'up vector turned the wrong way': ('up = rotation(-turn) @ self.up',
        'up = rotation(turn) @ self.up'),
    'estimated bias not removed': ('turn = (gyro - self.bias) * dt_s',
        'turn = gyro * dt_s'),
    'bias error does not grow the tilt error': ('transition[:3, 3:] = -spread',
        'transition[:3, 3:] = 0'),
    'bias error sign reversed': ('transition[:3, 3:] = -spread',
        'transition[:3, 3:] = spread'),
    'error not carried round with the turn': ('transition[:3, :3] = carry',
        'transition[:3, :3] = np.eye(3)'),
    'rotation average cut short': ('    return (np.eye(3) + (1.0 - math.cos(angle)) / angle**2 * k\n            +',
        '    return (np.eye(3)\n            +'),
    'gyro noise left out': ('noise = self.config.gyro_noise_std_rad_s**2 *',
        'noise = 0 *'),
    'bias drift left out': ('noise[3:, 3:] += np.eye(3)',
        'noise[3:, 3:] += 0 * np.eye(3)'),
    'starts from level': ('            self.up = acceleration / norm\n',
        ''),
    'starts from any reading': ('if magnitude_error > 0.2:',
        'if False:'),
    'size of gravity ignored': ('scale = min(1.0 + cfg.accel_magnitude_inflation * magnitude_error**2, cfg.max_accel_variance_scale)',
        'scale = 1.0'),
    'size penalty not capped': (', cfg.max_accel_variance_scale)',
        ', 1e9)'),
    'steady push trusted': ('cfg.disturbance_inflation * unexplained**2',
        '0 * unexplained**2'),
    'vibration counted as a push': ('weight = 1.0 - math.exp(-elapsed / cfg.disturbance_filter_s)',
        'weight = 1.0'),
    "filter's own uncertainty not allowed for": (' - 3.0 * gravity * self.tilt_std_rad)',
        ')'),
    'small differences count as pushes': ('disturbance - cfg.disturbance_floor_m_s2',
        'disturbance'),
    'tilt correction reversed': ('rotation(-correction[:3])',
        'rotation(correction[:3])'),
    'bias never learned': ('self.bias = self.bias + correction[3:]',
        'pass'),
    'covariance not reduced by a reading': ('self.covariance = remaining @ self.covariance @ remaining.T + variance * gain @ gain.T',
        'pass'),
    'heading error kept': ('keep[:3, :3] -= np.outer(self.up, self.up)',
        'pass'),
    'bad reading accepted': ('if acceleration.shape != (3,) or not np.all(np.isfinite(acceleration)):',
        'if False:'),
    'bad time step accepted': ('if not math.isfinite(dt_s) or not (self.config.min_dt_s <= dt_s <= self.config.max_dt_s):',
        'if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("imu_ekf", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "imu_ekf/filter.py").write_text(text)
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
