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
    'gains twice too low': ('gainpid/model.py', 'kp = (fast + slow) / (slope',
        'kp = .5 * (fast + slow) / (slope'),
    'integral gain wrong': ('gainpid/model.py', 'return kp, kp / (fast + slow),',
        'return kp, 2 * kp / (fast + slow),'),
    'derivative gain wrong': ('gainpid/model.py', 'kp * fast * slow / (fast + slow)',
        'kp * .12 * (fast + slow)'),
    "pump's slope wrong": ('gainpid/model.py', 'slope, fast, slow = 1.9 - u,',
        'slope, fast, slow = 1.9 - .5 * u,'),
    'gains not adapted': ('gainpid/model.py', 'np.interp(reference, schedule.reference, v)',
        'np.interp(.625, schedule.reference, v)'),
    'reaction cancelled when the request changes': ('gainpid/model.py', 'wanted = feedforward + kp * error +',
        'wanted = feedforward + 0 * error +'),
    'derivative with the wrong sign': ('gainpid/model.py', 'self.integral + kd * self.derivative',
        'self.integral - kd * self.derivative'),
    'derivative not smoothed': ('gainpid/model.py', 'dt / (smoothing + dt)',
        '1.0'),
    'integral keeps growing at the limit': ('gainpid/model.py', 'if command == wanted or (wanted - command) * error < 0:',
        'if True:'),
    'integral stuck at the limit': ('gainpid/model.py', 'if command == wanted or (wanted - command) * error < 0:',
        'if command == wanted:'),
    'target ignores what the pump can do': ('gainpid/model.py', 'rate = min(max((reference - self.target) / self.cfg.target_lambda_s, low), high)',
        'rate = (reference - self.target) / self.cfg.target_lambda_s'),
    'no help from the pump model while moving': ('gainpid/model.py', 'feedforward = hold + lag * rate / slope',
        'feedforward = hold'),
    'command not limited': ('gainpid/model.py', 'command = min(max(wanted, self.cfg.command_min), self.cfg.command_max)',
        'command = wanted'),
    'disturbance ignored': ('gainpid/model.py', '* actuator_rate + disturbance - flow)',
        '* actuator_rate - flow)'),
    "pump's quick reaction left out": ('gainpid/model.py', 'steady_flow(actuator) + zero_time_constant(actuator) * actuator_rate',
        'steady_flow(actuator)'),
    'overshoot only seen upwards': ('gainpid/model.py', 'direction = 1 if s["reference"] > before else -1',
        'direction = -1'),
    'unsettled change called settled': ('gainpid/model.py', 'None if settled == len(part) else',
        '0.0 if settled == len(part) else'),
    'settling judged across a disturbance': ('gainpid/model.py', 'end = min([*later, cfg.duration_s])',
        'end = cfg.duration_s'),
    'sensor noise acts on the pump': ('gainpid/model.py', 'flow += dt * flow_rate',
        'flow += dt * flow_rate + noise[k]'),
    'changes in the wrong order accepted': ('gainpid/model.py', 'any(not a < b for a, b in zip(starts, starts[1:]))',
        'False'),
    'missing disturbance value accepted': ('gainpid/model.py', 'if not math.isfinite(d["amplitude"]) or',
        'if'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("gainpid", "tests", "examples"):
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
