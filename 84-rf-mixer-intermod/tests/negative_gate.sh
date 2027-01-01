#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "rfmixer/model.py").read_text()
mutants = {
    'oscillator at half strength': ('(0, 1): cfg.lo_vpeak_v / 2, (0, -1): cfg.lo_vpeak_v / 2',
        '(0, 1): cfg.lo_vpeak_v / 4, (0, -1): cfg.lo_vpeak_v / 4'),
    'seventh order missing': ('range(1, 8)',
        'range(1, 7)'),
    'steady output doubled': ('sides = 1.0 if frequency == 0 else 2.0',
        'sides = 2.0'),
    'signs ignored when terms meet': ('abs(sum(sum(orders.values()) for _, _, _, orders in chosen))',
        'sum(abs(sum(orders.values())) for _, _, _, orders in chosen)'),
    'level in the wrong decibels': ('frequency, peak, 20.0 * math.log10(peak)',
        'frequency, peak, 10.0 * math.log10(peak)'),
    'upper edge of the band ignored': ('<= frequency <= cfg.if_high_hz',
        '<= frequency'),
    'wanted output counted as a spur': ('in_band, desired, in_band and not desired,',
        'in_band, desired, in_band,'),
    'interference on the wanted output hidden': ('level(others) if desired else 0.0',
        '0.0'),
    'wanted level includes interference': ('level(wanted) if desired else 0.0, level',
        'level(group) if desired else 0.0, level'),
    'no warning about interference': ('    if hidden > 0:',
        '    if False:'),
    'equal frequencies split': ('line[0] - groups[-1][0][0] <= cfg.frequency_tolerance_hz',
        'line[0] == groups[-1][0][0]'),
    'absent signals listed': ('if peak <= 1e-12 * sides *',
        'if peak < 0 * sides *'),
    'image missed': ('for sign in (1, -1):',
        'for sign in (1,):'),
    'harmonic of the unwanted input ignored': ('(sign * target - n * cfg.lo_hz) / m',
        '(sign * target - n * cfg.lo_hz)'),
    'unwanted input level wrong': ('20.0 * math.log10(level / wanted)',
        '10.0 * math.log10(level / wanted)'),
    'image not marked': (', (m, n) == (1, -1)))',
        ', False))'),
    'strongest spur taken from all lines': ('max((p.peak_dbv for p in band_spurs)',
        'max((p.peak_dbv for p in lines)'),
    'wanted output outside the band not reported': ('if wanted and not wanted.in_if_band:',
        'if False:'),
    'wide tolerance accepted': ('if self.frequency_tolerance_hz > 1e-6 *',
        'if self.frequency_tolerance_hz > 1e6 *'),
    'missing setting accepted': ('if not all(math.isfinite(x)',
        'if not all(True or math.isfinite(x)'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("rfmixer", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "rfmixer/model.py").write_text(text)
        return subprocess.run([sys.executable, "-B", "-m", "pytest", "-qx", "-p", "no:cacheprovider", "tests"], cwd=tmp,
                              env={**os.environ, "PYTHONPATH": tmp}, capture_output=True, text=True)
result = run(source)
if result.returncode:
    sys.exit("FAIL: tests fail before any mutation\n" + result.stdout + result.stderr)
for name, (old, new) in mutants.items():
    assert source.count(old) == 1, name
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 4)) as pool:
    results = pool.map(lambda name: run(source.replace(*mutants[name])), mutants)
    for name, result in zip(mutants, results):
        if result.returncode != 1 or "\nFAILED " not in result.stdout or "\nERROR " in result.stdout:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}{result.stderr}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
