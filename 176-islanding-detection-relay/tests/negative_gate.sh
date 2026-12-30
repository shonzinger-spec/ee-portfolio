#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "relay/model.py").read_text()
mutants = {
    'drift not removed': ('    x = dither - drift @ (drift.T @ dither)\n    y = deviation[use] - drift @ (drift.T @ deviation[use])',
        '    x = dither\n    y = deviation[use]'),
    'coherence not required': (' and coherence[k] >= config.response_coherence_trip',
        ''),
    'ratio not required': ('ratio[k] > config.response_ratio_trip and ',
        ''),
    'reactive dither left out': ('dither = np.column_stack((fd[use], qd[use]))',
        'dither = np.column_stack((fd[use], 0 * qd[use]))'),
    'active persistence ignored': ('active_count >= samples(config.response_persistence_s)',
        'active_count >= 1'),
    'passive persistence ignored': ('passive_count >= samples(config.passive_persistence_s)',
        'passive_count >= 1'),
    'frequency limit ignored': ('abs(freq[k] - config.nominal_frequency_hz) > config.passive_frequency_limit_hz or',
        'False or'),
    'voltage limits ignored': ('volt[k] < config.passive_voltage_min_pu or volt[k] > config.passive_voltage_max_pu',
        'False'),
    'lost measurement ignored': ('elif missing_count >= samples(config.missing_persistence_s):',
        'elif False:'),
    'missing reading clears a pickup': ('elif not missing:',
        'else:'),
    'trip not latched': ('trip[k], cause[k] = bool(latched), latched',
        'trip[k], cause[k] = bool(latched), latched; latched = 0'),
    'missing readings not removed': ('    use = np.isfinite(deviation)\n',
        '    use = np.ones(len(deviation), dtype=bool)\n    deviation = np.nan_to_num(deviation, nan=-60.0)\n'),
    'weak dither reported as usable': ('            active_available[k] = (',
        '            active_available[k] = True or ('),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("relay", "tests", "examples"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "relay/model.py").write_text(text)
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
