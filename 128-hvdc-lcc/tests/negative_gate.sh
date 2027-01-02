#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
mutants = {
    'bridge voltage 2% too high': ('hvdc_lcc/model.py', 'K_BRIDGE = 3 *',
        'K_BRIDGE = 1.02 * 3 *'),
    'commutation drop ignored': ('hvdc_lcc/model.py', 'return BRIDGES * 3 / math.pi * self.commutation_reactance_ohm',
        'return 0.0'),
    'line resistance ignored': ('hvdc_lcc/model.py', '(v_rect - v_inv - cfg.line_resistance_ohm * current)',
        '(v_rect - v_inv)'),
    'inductance halved': ('hvdc_lcc/model.py', '/ cfg.smoothing_inductance_h\n        current',
        '/ (cfg.smoothing_inductance_h / 2)\n        current'),
    'disturbance does not lower the voltage': ('hvdc_lcc/model.py', 'v_rect = cfg.no_load_kv(positive)',
        'v_rect = cfg.no_load_kv()'),
    'disturbance also hits the far end': ('hvdc_lcc/model.py', 'v_inv = cfg.no_load_kv()',
        'v_inv = cfg.no_load_kv(positive)'),
    'sequences swapped': ('hvdc_lcc/model.py', 'return float(abs(v[0] + turn * v[1] + turn**2 * v[2]) / 3), float(abs(v[0] + turn**2 * v[1] + turn * v[2]) / 3)',
        'return float(abs(v[0] + turn**2 * v[1] + turn * v[2]) / 3), float(abs(v[0] + turn * v[1] + turn**2 * v[2]) / 3)'),
    'receiving end never takes over': ('hvdc_lcc/model.py', 'gamma = inverter.step(',
        'gamma = gamma_min; inverter.step('),
    'no margin between the two controllers': ('hvdc_lcc/model.py', '(1 - cfg.current_margin) * order',
        'order'),
    'rectifier turns the wrong way': ('hvdc_lcc/model.py', 'rectifier.step(current - order',
        'rectifier.step(order - current'),
    'current limit ignored': ('hvdc_lcc/model.py', ', cfg.max_current_ka)\n',
        ', 1e9)\n'),
    'order not lowered when the voltage collapses': ('hvdc_lcc/model.py', '        if cfg.low_voltage_limit:',
        '        if False:'),
    'integral keeps growing at the limit': ('hvdc_lcc/model.py', 'self.integral = min(max(self.integral + self.ki * error * dt, self.low), self.high)',
        'self.integral = self.integral + self.ki * error * dt'),
    'angle not limited': ('hvdc_lcc/model.py', 'return min(max(self.kp * error + self.integral, self.low), self.high)',
        'return self.kp * error + self.integral'),
    'disturbance never ends': ('hvdc_lcc/model.py', 'start <= k < end',
        'start <= k'),
    'start not settled': ('hvdc_lcc/model.py', 'return current, math.acos(cosine), voltage',
        'return current * 0.7, math.acos(cosine), voltage'),
    'impossible power accepted': ('hvdc_lcc/model.py', 'if current > cfg.max_current_ka or cosine',
        'if cosine > 2 or cosine'),
    'ripple counted for one bridge': ('hvdc_lcc/model.py', 'ripple_kv = cfg.no_load_kv() * negative',
        'ripple_kv = cfg.no_load_kv() * negative / 2'),
    'received power is the sent power': ('hvdc_lcc/model.py', '(v_rect * current, v_inv * current,',
        '(v_rect * current, v_rect * current,'),
    'firing times wrong': ('hvdc_lcc/model.py', '"time_s": angle / 360 / frequency_hz',
        '"time_s": angle / 180 / frequency_hz'),
    'missing setting accepted': ('hvdc_lcc/model.py', 'or not math.isfinite(value):\n                raise ValueError(f"{item.name} must be a finite',
        'or False:\n                raise ValueError(f"{item.name} must be a finite'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("hvdc_lcc", "tests", "examples"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        if change:
            path, old, new = change
            text = (root / path).read_text()
            assert text.count(old) == 1, old
            (Path(tmp) / path).write_text(text.replace(old, new))
        return subprocess.run([sys.executable, "-B", "-m", "pytest", "-qx", "-p", "no:cacheprovider", "tests"], cwd=tmp,
                              env={**os.environ, "PYTHONPATH": tmp}, capture_output=True, text=True)
result = run()
if result.returncode:
    sys.exit("FAIL: tests fail before any mutation\n" + result.stdout + result.stderr)
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 4)) as pool:
    results = pool.map(lambda name: run(mutants[name]), mutants)
    for name, result in zip(mutants, results):
        if result.returncode != 1 or "\nFAILED " not in result.stdout or "\nERROR " in result.stdout:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}{result.stderr}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
