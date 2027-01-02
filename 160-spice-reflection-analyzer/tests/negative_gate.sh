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
    'waves mixed up': ('reflection/model.py', 'return (w.voltage_v + z0_ohm * w.current_a) / 2, (w.voltage_v - z0_ohm * w.current_a) / 2',
        'return (w.voltage_v - z0_ohm * w.current_a) / 2, (w.voltage_v + z0_ohm * w.current_a) / 2'),
    'line impedance wrong': ('reflection/model.py', 'port_waves(w, z0_ohm)\n',
        'port_waves(w, 50.0)\n'),
    'first period used': ('reflection/model.py', 'one_period(t, x, end, period_s, samples) for x in (a, b)]',
        'one_period(t, x, t[0] + period_s, period_s, samples) for x in (a, b)]'),
    'last sample counted twice': ('reflection/model.py', 'np.arange(samples) / samples, t, x)',
        'np.arange(samples) / (samples - 1), t, x)'),
    'unsettled record accepted': ('reflection/model.py', 'if drift > settled:',
        'if False:'),
    'only the incident wave checked for settling': ('reflection/model.py', 'for x, y in zip(last, before)) / swing',
        'for x, y in zip(last[:1], before[:1])) / swing'),
    'record of one period accepted': ('reflection/model.py', 'if end - t[0] < 2 * period_s',
        'if end - t[0] < period_s'),
    'frequency off by one harmonic': ('reflection/model.py', 'np.round(np.arange(1, samples // 4)',
        'np.round(np.arange(0, samples // 4 - 1)'),
    'amplitude half too small': ('reflection/model.py', '(2 * np.fft.rfft(x)',
        '(np.fft.rfft(x)'),
    'reflection upside down': ('reflection/model.py', 'gamma = fb[strong] / fa[strong]',
        'gamma = fa[strong] / fb[strong]'),
    'reflection loses its phase': ('reflection/model.py', 'gamma = fb[strong] / fa[strong]',
        'gamma = np.abs(fb[strong] / fa[strong]) + 0j'),
    'weak frequencies kept': ('reflection/model.py', 'np.abs(fa) >= min_incident * np.abs(fa).max()',
        'np.abs(fa) > 1e-7'),
    'standing wave formula wrong': ('reflection/model.py', '(1 + size) / np.where(size < 1, 1 - size, 1)',
        '1 / np.where(size < 1, 1 - size, 1)'),
    'load formula wrong': ('reflection/model.py', 'z0_ohm * (1 + gamma) / (1 - gamma)',
        'z0_ohm * (1 - gamma) / (1 + gamma)'),
    'limit reversed': ('reflection/model.py', 'over = vswr > vswr_limit',
        'over = vswr < vswr_limit'),
    'voltage ratio called power': ('reflection/model.py', 'np.sum(np.abs(fb) ** 2) / np.sum(np.abs(fa) ** 2)',
        'np.sum(np.abs(fb)) / np.sum(np.abs(fa))'),
    'reversed current not noticed': ('reflection/model.py', '"more_back_than_sent": returned > 1.001',
        '"more_back_than_sent": returned > 1e9'),
    'arrival found too late': ('reflection/model.py', 'share: float = 0.05',
        'share: float = 0.9'),
    'arrival of a falling wave missed': ('reflection/model.py', 'np.argmax(np.abs(incident - incident[0])',
        'np.argmax((incident - incident[0])'),
    'time running backwards accepted': ('reflection/model.py', 'if np.any(np.diff(t) <= 0):',
        'if False:'),
    'too few samples accepted': ('reflection/model.py', 'np.count_nonzero(t > end - period_s) < 32',
        'False'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("reflection", "tests", "output"):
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
