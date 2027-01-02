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
    'first equation wrong': ('lorenz/model.py', 'cfg.sigma*(y-x)',
        'cfg.sigma*(y-.9*x)'),
    'second equation wrong': ('lorenz/model.py', 'x*(cfg.rho-z)-y',
        'x*(cfg.rho-z)-1.1*y'),
    'third equation wrong': ('lorenz/model.py', 'x*y-cfg.beta*z]',
        'x*y-.9*cfg.beta*z]'),
    'feedback cancels too little': ('lorenz/model.py', '-(cfg.sigma+cfg.rho)*y',
        '-.9*(cfg.sigma+cfg.rho)*y'),
    'no damping': ('lorenz/model.py', '-cfg.damping_gain*x)',
        '-0*x)'),
    'integration weights wrong': ('lorenz/model.py', '(k1 + 2 * k2 + 2 * k3 + k4)',
        '(1.5 * (k1 + k2 + k3 + k4))'),
    'integration half step wrong': ('lorenz/model.py', 'k2 = rhs(state + .5 * dt * k1, cfg)',
        'k2 = rhs(state + dt * k1, cfg)'),
    'feedback starts early': ('lorenz/model.py', 'active = k >= first\n',
        'active = k >= first - 500\n'),
    'limit ignored': ('lorenz/model.py', 'np.clip(control_input(q, cfg), -real.control_limit, real.control_limit)',
        'control_input(q, cfg)'),
    'held command refreshed anyway': ('lorenz/model.py', 'held if hold or real.sensor_noise else command(q)',
        'command(q)'),
    'updates at the wrong interval': ('lorenz/model.py', '(k - first) % hold == 0',
        '(k - first) % (2 * hold) == 0'),
    'noise left out': ('lorenz/model.py', 'rng.normal(0, real.sensor_noise, 3)',
        '0 * rng.normal(0, real.sensor_noise, 3)'),
    'different rho left out': ('lorenz/model.py', 'plant = changed if active else cfg',
        'plant = cfg'),
    'controller knows the true rho': ('lorenz/model.py', 'control_input(q, cfg), -real',
        'control_input(q, changed), -real'),
    'largest control understated': ('lorenz/model.py', 'np.max(np.abs(on[:, 5]))',
        'np.min(np.abs(on[:, 5]))'),
    'time to settle off': ('lorenz/model.py', 'on[far[-1] + 1, 0] - on[0, 0]',
        'on[far[-1] + 1, 0]'),
    'never settling goes unnoticed': ('lorenz/model.py', 'None if far[-1] + 1 == len(on) else float(on[far[-1] + 1, 0] - on[0, 0])',
        'float(on[min(far[-1] + 1, len(on) - 1), 0] - on[0, 0])'),
    'rising measure not counted': ('lorenz/model.py', 'int(np.sum(np.diff(on[:, 4]) > 1e-12))',
        '0'),
    'measure not halved': ('lorenz/model.py', 'return .5*float(q@q)',
        'return float(q@q)'),
    'negative gain accepted': ('lorenz/model.py', 'if min(self.sigma,self.rho,self.beta,self.damping_gain,',
        'if min(self.sigma,self.rho,self.beta,'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("lorenz", "tests", "examples"):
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
