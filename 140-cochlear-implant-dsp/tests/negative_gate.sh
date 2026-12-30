#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "ci_dsp/model.py").read_text()
mutants = {
    'weakest bands selected': ('(-envelopes[frame_i, i], i)',
        '(envelopes[frame_i, i], i)'),
    'band power averaged': ('np.sqrt(power[bins].sum())',
        'np.sqrt(power[bins].mean() * 2)'),
    'bands reversed': ('for bins in bands]\n\n',
        'for bins in bands[::-1]]\n\n'),
    'band edges shifted': ('np.sqrt(centers[:-1] * centers[1:])',
        'centers[1:]'),
    'top edge bin lost': ('bands[-1] |= freqs == edges[-1]',
        'bands[-1] &= freqs < 0.9 * edges[-1]'),
    'no window': ('window = np.hanning(cfg.frame_length)',
        'window = np.ones(cfg.frame_length)'),
    'envelope scale wrong': ('scale = 2 /',
        'scale = 1 /'),
    'noise floor ignored': ('envelopes[frame_i] > cfg.noise_floor',
        'envelopes[frame_i] > 0'),
    'silent bands allowed': ('        if silent:',
        '        if False:'),
    'level curve replaced': ('np.log1p(cfg.compression_k * env) / np.log1p(cfg.compression_k * cfg.level_reference)',
        'env / cfg.level_reference'),
    'level not limited': ('float(np.clip(level, 0.0, 1.0))',
        'float(level)'),
    'event before its frame is complete': ('event_time = frame_end_s +',
        'event_time = frame_end_s - 0.008 +'),
    'events overlap': ('slot * cfg.event_slot_s',
        '0 * cfg.event_slot_s'),
    'event order by strength': ('chosen = sorted(ranked[:cfg.selected_channels])',
        'chosen = ranked[:cfg.selected_channels]'),
    'one band too few': ('ranked[:cfg.selected_channels]',
        'ranked[:max(1, cfg.selected_channels - 1)]'),
    'short audio accepted': ('len(x) < cfg.frame_length or ',
        ''),
    'loud audio accepted': ('if np.max(np.abs(x)) > 1.0:',
        'if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("ci_dsp", "tests", "examples"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "ci_dsp/model.py").write_text(text)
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
