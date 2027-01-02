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
    'input level not removed': ('n4sid/model.py', '(u_raw - u_mean) / u_scale',
        '(u_raw - 0 * u_mean) / u_scale'),
    'output level not removed': ('n4sid/model.py', '(y_raw - y_mean) / y_scale',
        '(y_raw - 0 * y_mean) / y_scale'),
    'future inputs not separated': ('n4sid/model.py', 'np.linalg.lstsq(np.vstack((past, uf)).T, yf.T, rcond=1e-10)',
        'np.linalg.lstsq(past.T, yf.T, rcond=1e-10)'),
    'past outputs left out': ('n4sid/model.py', 'past = np.vstack((everything[:m * s], block_hankel(y, s, 0, ncols)))',
        'past = everything[:m * s]'),
    'states one sample late': ('n4sid/model.py', 'u[s:s + ncols], y[s:s + ncols]',
        'u[s - 1:s - 1 + ncols], y[s - 1:s - 1 + ncols]'),
    'B not scaled back': ('n4sid/model.py', 'B = ab[:, :order], ab[:, order:] / u_scale',
        'B = ab[:, :order], ab[:, order:]'),
    'C not scaled back': ('n4sid/model.py', 'cd[:, :order] * y_scale[:, None], ',
        'cd[:, :order], '),
    'D not scaled back': ('n4sid/model.py', 'cd[:, order:] * y_scale[:, None] / u_scale',
        'cd[:, order:] * y_scale[:, None]'),
    'Q and R swapped': ('n4sid/model.py', '"Q": covariance[:order, :order], "S": covariance[:order, order:], "R": covariance[order:, order:]',
        '"Q": covariance[order:, order:], "S": covariance[:order, order:], "R": covariance[:order, :order]'),
    'S turned around': ('n4sid/model.py', '"S": covariance[:order, order:]',
        '"S": covariance[order:, :order]'),
    'flat channel accepted': ('n4sid/model.py', '    if len(flat):',
        '    if False:'),
    'weak excitation accepted': ('n4sid/model.py', 'if excitation[-1] < EXCITATION_MIN * excitation[0]:',
        'if False:'),
    'order too high accepted': ('n4sid/model.py', 'if order > p * (s - 1) or singular[order - 1] <= 1e-9 * singular[0]:',
        'if False:'),
    'order hint off by one': ('n4sid/model.py', 'np.argmax(values[:-1] / values[1:])) + 1',
        'np.argmax(values[:-1] / values[1:])) + 2'),
    'prediction looks at all outputs': ('n4sid/model.py', 'free[:settle].reshape(-1, len(A)), (y - forced)[:settle].ravel()',
        'free.reshape(-1, len(A)), (y - forced).ravel()'),
    'prediction without the level': ('n4sid/model.py', 'return forced + free @ start + model["output_mean"]',
        'return forced + free @ start'),
    'start of the test not fitted': ('n4sid/model.py', 'return forced + free @ start +',
        'return forced + 0 * free @ start +'),
    'tested on what it learned': ('n4sid/model.py', 'model = identify_n4sid(u[:cut], y[:cut], config)',
        'model = identify_n4sid(u, y, config)'),
    'fit percentage without the average': ('n4sid/model.py', 'np.linalg.norm(measured - measured.mean(axis=0), axis=0)',
        'np.linalg.norm(measured, axis=0)'),
    'simulation ignores noise in the state': ('n4sid/model.py', 'x[k + 1] += rng',
        'x[k + 1] += 0 * rng'),
    'CSV columns mixed up': ('n4sid/model.py', '[float(row[c]) for c in input_columns]',
        '[float(row[c]) for c in sorted(input_columns)]'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("n4sid", "tests", "examples"):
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
