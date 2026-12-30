#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "bubble_demod/dsp.py").read_text()
mutants = {
    'air at start-up learned as normal': ('            if not low <= amplitude[k] <= high:',
        '            if False:'),
    'dead start-up reference trusted': ('reference_ok = low <= ref_amp <= high',
        'reference_ok = True'),
    'missing signal ignored': ('            cause[k] = 3\n',
        '            cause[k] = 0\n'),
    'half-missing blocks accepted': ('>= 0.5\n    mean',
        '>= 0.0\n    mean'),
    'amplitude change ignored': ('score[k] = max(amp_part, phase_part)',
        'score[k] = phase_part'),
    'phase change ignored': ('score[k] = max(amp_part, phase_part)',
        'score[k] = amp_part'),
    'one block is enough': ('run >= config.min_consecutive or',
        'run >= 1 or'),
    'alarm never clears': ('quiet < config.min_consecutive)',
        'True)'),
    'reference follows a bubble': ('elif score[k] < 0.5 and k',
        'elif k'),
    'reference never follows drift': ('                ref_amp += follow * (amplitude[k] - ref_amp)\n',
        '                pass\n'),
    'phase reference never follows drift': ('                ref_phase += follow * float(_wrap(phase[k] - ref_phase))\n',
        ''),
    'alarm time back-dated': ('(alarm_blocks[0] + 1) * cycles',
        '(alarm_blocks[0] - config.min_consecutive + 1) * cycles'),
    'no minimum amplitude change': ('config.min_amplitude_drop * ref_amp)',
        '0.0)'),
    'noise level ignored': ('max(config.z_threshold * amp_sigma,',
        'max(0.0,'),
    'quadrature sign reversed': ('q = -2 *',
        'q = 2 *'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("bubble_demod", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "bubble_demod/dsp.py").write_text(text)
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
