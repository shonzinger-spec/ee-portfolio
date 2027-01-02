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
    'echo has the wrong sign': ('bergeron/model.py', '(resistance_ohm - surge_impedance_ohm) / (',
        '(surge_impedance_ohm - resistance_ohm) / ('),
    'echo at the source has the wrong sign': ('bergeron/model.py', 'returned[k] * (resistance - zc)',
        'returned[k] * (zc - resistance)'),
    'wave returns at once': ('bergeron/model.py', 'returned[k] = far * arriving[k - d]',
        'returned[k] = far * arriving[k]'),
    'wave arrives one step late': ('bergeron/model.py', 'arriving[k] = sent[k - d]',
        'arriving[k] = sent[k - d - 1] if k > d else 0'),
    'source not divided by the line': ('bergeron/model.py', 'emf[k] * zc / (resistance + zc)',
        'emf[k]'),
    'phases in the wrong order': ('bergeron/model.py', 'PHASE_SHIFT_DEG = (0.0, -120.0, 120.0)',
        'PHASE_SHIFT_DEG = (0.0, 120.0, -120.0)'),
    'rms taken for peak': ('bergeron/model.py', 'math.sqrt(2 / 3)',
        'math.sqrt(1 / 3)'),
    'frequency fixed': ('bergeron/model.py', '2 * np.pi * cfg.frequency_hz * (t',
        '2 * np.pi * 50 * (t'),
    'closing angle counted from zero time': ('bergeron/model.py', '(t - cfg.close_time_s)',
        't'),
    'source current has the wrong sign': ('bergeron/model.py', '(sent - returned) / zc',
        '(returned - sent) / zc'),
    'far-end current doubled': ('bergeron/model.py', '(1 - far) * arriving / zc',
        '(1 - far) * arriving / zc * 2'),
    'resistor stays in': ('bergeron/model.py', 'np.where(k < bypassed, cfg',
        'np.where(k >= 0, cfg'),
    'resistor ignored': ('bergeron/model.py', 'np.where(k < bypassed, cfg.insertion_resistance_ohm, 0.0)',
        '0.0'),
    'all phases close together': ('bergeron/model.py', 'cfg.samples(cfg.close_time_s + delay)',
        'cfg.samples(cfg.close_time_s + 0 * delay)'),
    'peak of phase A only': ('bergeron/model.py', '"peak_per_unit": float(peaks.max() / cfg.peak_kv)',
        '"peak_per_unit": float(peaks[0] / cfg.peak_kv)'),
    'voltage between the wrong phases': ('bergeron/model.py', 'np.roll(load_v, -1, axis=1)',
        'np.roll(load_v, 1, axis=0)'),
    'study leaves out the resistor': ('bergeron/model.py', 'for c in (cfg, resistor, single))',
        'for c in (cfg, cfg, single))'),
    'phases closed at the wrong moments': ('bergeron/model.py', '(0.0, 1 / 3, 1 / 6)',
        '(0.0, 1 / 6, 1 / 3)'),
    'record too short accepted': ('bergeron/model.py', '+ self.one_way_delay_s > self.duration_s:',
        '> self.duration_s:'),
    'uneven time step accepted': ('bergeron/model.py', 'if abs(value / self.dt_s - round(value / self.dt_s)) > 1e-6:',
        'if False:'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("bergeron", "tests", "examples"):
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
