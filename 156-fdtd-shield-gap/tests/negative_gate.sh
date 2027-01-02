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
    'magnetic field half as strong': ('fdtd/solver.py', 'hx -= (dt / (MU0 * dx))',
        'hx -= (dt / (2 * MU0 * dx))'),
    'electric field half as strong': ('fdtd/solver.py', '(dt / (EPS0 * dx)) * (\n',
        '(dt / (2 * EPS0 * dx)) * (\n'),
    'edges reflect': ('fdtd/solver.py', 'mur = (C0 * dt - dx) / (C0 * dt + dx)',
        'mur = 0.0'),
    'left edge is a mirror': ('fdtd/solver.py', 'ez[1:-1, 0] = old[1:-1, 1] + mur * (ez[1:-1, 1] - old[1:-1, 0])',
        'ez[1:-1, 0] = 0.0'),
    'source twice as strong': ('fdtd/solver.py', '* config.source_current_a_m2 * ramp',
        '* 2 * config.source_current_a_m2 * ramp'),
    'source at another frequency': ('fdtd/solver.py', 'math.sin(omega * (t - dt / 2))',
        'math.sin(1.1 * omega * (t - dt / 2))'),
    'walls do not hold': ('fdtd/solver.py', '        ez[metal] = 0.0\n',
        '        ez[metal] *= 0.5\n'),
    'gap in the wrong place': ('fdtd/solver.py', 'low = (y0 + y1) // 2 - config.gap_width_cells // 2',
        'low = y0 + 2'),
    'gap one cell wider': ('fdtd/solver.py', 'metal[low:low + config.gap_width_cells, x1]',
        'metal[low:low + config.gap_width_cells + 1, x1]'),
    'no absorption in the box': ('fdtd/solver.py', 'config.absorption_s_m * dt / (2 * EPS0)',
        '0.0'),
    'absorption twice as strong': ('fdtd/solver.py', 'config.absorption_s_m * dt / (2 * EPS0)',
        'config.absorption_s_m * dt / EPS0'),
    'absorption without the box too': ('fdtd/solver.py', '    if box != "none":\n',
        '    if True:\n'),
    'amplitude doubled': ('fdtd/solver.py', 'amplitude = 2 / window',
        'amplitude = 4 / window'),
    'amplitude keeps old windows': ('fdtd/solver.py', 'cosine[:], sine[:] = 0.0, 0.0',
        'pass'),
    'stops too early': ('fdtd/solver.py', 'settled = change < config.settle_tolerance',
        'settled = True'),
    'never says that it has not settled': ('fdtd/solver.py', 'np.array(seen).T)), n, settled, change)',
        'np.array(seen).T)), n, True, change)'),
    'probes mixed up': ('fdtd/solver.py', 'places = tuple(np.array([(y, x) for x, y in probes.values()]).T)',
        'places = tuple(np.array([(y, x) for x, y in reversed(probes.values())]).T)'),
    'shielding upside down': ('fdtd/solver.py', 'np.maximum(free.amplitude_v_m, 1e-300) / np.maximum(boxed.amplitude_v_m, 1e-300)',
        'np.maximum(boxed.amplitude_v_m, 1e-300) / np.maximum(free.amplitude_v_m, 1e-300)'),
    'power taken for field': ('fdtd/solver.py', 'return 20 * np.log10(np.maximum(free',
        'return 10 * np.log10(np.maximum(free'),
    'too coarse grid accepted': ('fdtd/solver.py', 'if self.cells_per_wavelength < 15:',
        'if False:'),
    'cells in the box counted as outside': ('fdtd/solver.py', 'region[max(0, y0 - distance):y1 + distance + 1, max(0, x0 - distance):x1 + distance + 1] = False',
        'pass'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("fdtd", "tests", "examples"):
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
