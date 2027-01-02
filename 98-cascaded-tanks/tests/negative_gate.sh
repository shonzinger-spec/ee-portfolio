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
    "inlet ignores the first tank's level": ('tankcascade/model.py', '(supply_head-level1)/supply_head',
        '(supply_head)/supply_head'),
    'water only flows forwards': ('tankcascade/model.py', 'return math.copysign(coefficient*math.sqrt(abs(delta)),delta)',
        'return coefficient*math.sqrt(abs(delta))'),
    'valve reacts too slowly': ('tankcascade/model.py', '/config.valve_time_constant_s',
        '/(2*config.valve_time_constant_s)'),
    'time stepping wrong': ('tankcascade/model.py', '(k1+2*k2+2*k3+k4)',
        '(k1+3*k2+1*k3+k4)*1.002'),
    'second tank has the wrong size': ('tankcascade/model.py', 'dh2=(qc-qo)/config.tank2_area_m2',
        'dh2=(qc-qo)/config.tank1_area_m2'),
    'damping acts the wrong way': ('tankcascade/model.py', 'raw=-(measurement-self.last_measurement)/dt',
        'raw=(measurement-self.last_measurement)/dt'),
    'damping not smoothed': ('tankcascade/model.py', 'dt/(self.config.derivative_tau_s+dt)',
        '1.0'),
    'correction winds up at the limit': ('tankcascade/model.py', 'if near and not (drives_further_high or drives_further_low):',
        'if near:'),
    'slow correction learns from large errors': ('tankcascade/model.py', 'near=self.config.integral_band is None or abs(error)<=self.config.integral_band',
        'near=True'),
    'slow correction missing': ('tankcascade/model.py', 'self.integral+=self.config.ki*error*dt',
        'self.integral+=0.0'),
    'slow loop runs too rarely': ('tankcascade/model.py', 'if i%updates_per_outer==0:',
        'if i%(2*updates_per_outer)==0:'),
    'controller always knows the real outlet': ('tankcascade/model.py', '(config.outlet_estimate_factor*config.outlet',
        '(config.outlet'),
    'sensor noise missing': ('tankcascade/model.py', 'float(level2[i]+noise[i])',
        'float(level2[i])'),
    'overflow not counted': ('tankcascade/model.py', 'spilled[i]+max(0.0,over)*h',
        'spilled[i]'),
    'steady level of the first tank wrong': ('tankcascade/model.py', 'level1=level2+(flow/config.intertank_coefficient_m25_s)**2',
        'level1=level2'),
    'unreachable level not noticed': ('tankcascade/io.py', 'if not steady_state(config,level,head).reachable:',
        'if False:'),
    'overflow not reported': ('tankcascade/io.py', '    if spilled>0:found',
        '    if False:found'),
    'test cases not applied': ('tankcascade/io.py', 'result=simulate(replace(config,**values),scenario)',
        'result=simulate(config,scenario)'),
    'uneven loop periods accepted': ('tankcascade/model.py', ' or abs(ratio-round(ratio))>1e-9',
        ''),
    'missing setting accepted': ('tankcascade/model.py', 'if not all(math.isfinite(v) for v in vals) or min(vals)<=0:',
        'if min(vals)<=0:'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("tankcascade", "tests", "examples"):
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
