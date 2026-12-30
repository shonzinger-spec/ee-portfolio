#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "pwv/model.py").read_text()
mutants = {
    'foot searched forward': ('for idx in range(int(peak), max(2, upstroke) - 1, -1):',
        'for idx in range(max(2, upstroke), int(peak) + 1):'),
    'foot threshold moved': ('baseline + .10 * float',
        'baseline + .30 * float'),
    'no smoothing': ('taps = max(1, int(round(.014 * sample_rate_hz)))',
        'taps = 1'),
    'filter length fixed in samples': ('taps = max(1, int(round(.014 * sample_rate_hz)))',
        'taps = 7'),
    'smoothing uses later samples': ('mode="full")[:len(x)]',
        'mode="same")'),
    'fixed peak spacing': ('refractory = .6 * period_s * sample_rate_hz',
        'refractory = .45 * sample_rate_hz'),
    'noise accepted as pulses': ('part[peaks].max() < MIN_PERIODICITY',
        'part[peaks].max() < -1'),
    'double period accepted': ('part[peaks] >= 0.85 * part[peaks].max()',
        'part[peaks] >= part[peaks].max()'),
    'too-fast rate accepted': ('return period if period >= 0.97 * 60 / HEART_RATE_RANGE_BPM[1] else None',
        'return period'),
    'sites with different rates accepted': (' or abs(periods[0] - periods[1]) > .1 * periods[0]',
        ''),
    'pairing limit removed': (' & (distal <= p + max_delay_s)',
        ''),
    'last distal beat taken': ('delays.append(float(later[0] - p))',
        'delays.append(float(later[-1] - p))'),
    'velocity averaged beat by beat': ('float(cfg.path_length_m / np.mean(transit))',
        'float(np.mean(cfg.path_length_m / transit))'),
    'bias sign reversed': ('(np.mean(transit)-true_transit)*1000',
        '(true_transit-np.mean(transit))*1000'),
    'cubic term removed': ('(2*p0-5*p1+4*p2-p3)*f*f\n',
        '0\n'),
    'fast heart rates accepted': ('<= self.heart_rate_bpm <= HEART_RATE_RANGE_BPM[1]',
        '<= self.heart_rate_bpm'),
    'ambiguous delay accepted': ('if self.transit_time_s > max_transit_s(60 / self.heart_rate_bpm):',
        'if False:'),
    'nonfinite settings accepted': ('if not np.isfinite(values).all():',
        'if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("pwv", "tests", "examples"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "pwv/model.py").write_text(text)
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
