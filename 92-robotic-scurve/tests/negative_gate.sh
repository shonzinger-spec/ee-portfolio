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
    'last jerk reversed': ('scurve/planner.py', '(1.0, 0.0, -1.0, 0.0, -1.0, 0.0, 1.0)',
        '(1.0, 0.0, -1.0, 0.0, -1.0, 0.0, -1.0)'),
    'speed misses the jerk term': ('scurve/planner.py', 'v += a*step + 0.5*j*step**2',
        'v += a*step'),
    'position misses the jerk term': ('scurve/planner.py', '+ 0.5*a*step**2 + j*step**3/6.0',
        '+ 0.5*a*step**2'),
    'acceleration limit halved': ('scurve/planner.py', 't_j_limit = max_acceleration / max_jerk',
        't_j_limit = 0.5 * max_acceleration / max_jerk'),
    'acceleration limit ignored': ('scurve/planner.py', 't_j = min(t_j_limit, math.sqrt(peak_velocity / max_jerk))',
        't_j = math.sqrt(peak_velocity / max_jerk)'),
    'top speed never reached': ('scurve/planner.py', '            peak_velocity = move.max_velocity\n',
        '            peak_velocity = 0.9 * move.max_velocity\n'),
    'short move slower than needed': ('scurve/planner.py', 'peak_velocity = (lo+hi)/2.0',
        'peak_velocity = 0.9*(lo+hi)/2.0'),
    'short move treated as long': ('scurve/planner.py', 'if distance >= distance_at_vmax:',
        'if True:'),
    'slowed motion scaled wrongly': ('scurve/planner.py', '                j = (direction * self.move.max_jerk * normalized_jerk\n                     / self.time_scale**3)',
        '                j = (direction * self.move.max_jerk * normalized_jerk\n                     / self.time_scale**2)'),
    'reported jerk scaled wrongly': ('scurve/planner.py', 'self.segment_jerks[phase]\n                / self.time_scale**3',
        'self.segment_jerks[phase]\n                / self.time_scale**2'),
    'impossible finish time accepted': ('scurve/planner.py', ' or synchronization_duration_s < base.duration_s',
        ''),
    'shared duration too long': ('scurve/planner.py', 'duration = max(plan_joint(move).duration_s for move in moves)',
        'duration = 2 * max(plan_joint(move).duration_s for move in moves)'),
    "straight path ignores a joint's speed": ('scurve/planner.py', 'min(m.max_velocity / d for m, d in moving)',
        'max(m.max_velocity / d for m, d in moving)'),
    "straight path ignores a joint's acceleration": ('scurve/planner.py', 'min(m.max_acceleration / d for m, d in moving)',
        'max(m.max_acceleration / d for m, d in moving)'),
    "straight path ignores a joint's jerk": ('scurve/planner.py', 'min(m.max_jerk / d for m, d in moving)',
        'max(m.max_jerk / d for m, d in moving)'),
    'joints not in proportion': ('scurve/planner.py', 'if not (straight and progress):',
        'if True:'),
    'last sample comes early': ('scurve/planner.py', 'duration = max(duration, math.ceil(duration / sample_period_s - 1e-9) * sample_period_s)',
        'pass'),
    'distance from the straight line hidden': ('scurve/io.py', 'np.max(np.ptp(progress, axis=0))',
        '0.0'),
    'sampling before the start accepted': ('scurve/planner.py', ' or np.any(t < 0)',
        ''),
    'unknown setting accepted': ('scurve/io.py', 'if missing or unknown:',
        'if missing:'),
    'text accepted as a number': ('scurve/planner.py', 'if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):',
        'if False:'),
    'missing setting accepted': ('scurve/planner.py', 'if not all(math.isfinite(value) for value in values):',
        'if False:'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("scurve", "tests"):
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
