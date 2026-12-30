#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "fetal_ecg/model.py").read_text()
mutants = {
    'maternal component returned as fetal': ('fetal_index = 1 - maternal_index',
        'fetal_index = maternal_index'),
    'no band-pass filter': ('filtered = bandpass(abdominal, cfg.sample_rate_hz)',
        'filtered = abdominal'),
    'filter shifts the signal': ('mode="reflect"), taps, "valid")',
        'mode="reflect"), np.roll(taps, 20), "valid")'),
    'weak beats reported anyway': ('elif regularity < MIN_REGULARITY:',
        'elif False:'),
    'missing maternal reference ignored': ('    if not reference_ok:',
        '    if False:'),
    'rate read at twice the period': ('>= 0.7 * np.max(acf[peaks])][0])',
        '>= 0.7 * np.max(acf[peaks])][-1])'),
    'long dead time after a beat': ('refractory_s: float = .24)',
        'refractory_s: float = .30)'),
    'no dead time after a beat': ('refractory_s: float = .24)',
        'refractory_s: float = .02)'),
    'true beats matched twice': ('j not in used and ',
        ''),
    'ICA does not rotate': ('        w_next = g.T @ z / len(z) - np.diag(gp.mean(axis=0)) @ w\n',
        '        w_next = w\n'),
    'adaptive filter always on': ('lms_applied = abs(ref_corr[fetal_index]) > LMS_USEFUL_CORRELATION',
        'lms_applied = True'),
    'adaptive filter never on': ('lms_applied = abs(ref_corr[fetal_index]) > LMS_USEFUL_CORRELATION',
        'lms_applied = False'),
    'adaptive filter sign reversed': ('weights += (mu',
        'weights -= (mu'),
    'polarity not corrected': ('    if skew < 0:',
        '    if False:'),
    'truth used in processing': ('    reference_ok = abs(',
        '    fetal_refined = fetal_refined + .1 * signals["fetal_truth"]\n    reference_ok = abs('),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("fetal_ecg", "tests", "examples"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "fetal_ecg/model.py").write_text(text)
        return subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-f", "-s", "tests"], cwd=tmp,
                              env={**os.environ, "PYTHONPATH": tmp}, capture_output=True, text=True)
result = run(source)
if result.returncode:
    sys.exit("FAIL: tests fail before any mutation\n" + result.stdout + result.stderr)
for name, (old, new) in mutants.items():
    assert source.count(old) == 1, name
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 1)) as pool:
    results = pool.map(lambda name: run(source.replace(*mutants[name])), mutants)
    for name, result in zip(mutants, results):
        if "FAIL:" not in result.stderr or "ERROR:" in result.stderr:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}{result.stderr}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
