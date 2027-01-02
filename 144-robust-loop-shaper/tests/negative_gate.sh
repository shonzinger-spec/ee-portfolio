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
    'second resonance missing': ('loopshape/model.py', '[1, 2 * case.damping2 * w2, w2**2])',
        '[0, 0, w2**2])'),
    'damping halved': ('loopshape/model.py', '[1, 2 * case.damping1 * w1, w1**2]',
        '[1, case.damping1 * w1, w1**2]'),
    'zero left out of the poles': ('loopshape/model.py', 'c.gain * np.array([1, c.zero_rad_s])',
        'c.gain * np.array([0, c.zero_rad_s])'),
    'phase margin measured from the wrong side': ('loopshape/model.py', 'np.degrees(np.angle(-value))',
        '180 - np.degrees(np.angle(-value))'),
    'gain margin halved': ('loopshape/model.py', '-20 * np.log10(-value)',
        '-10 * np.log10(-value)'),
    'gain margin has no sign': ('loopshape/model.py', 'float(-20 * np.log10(-value))',
        'float(abs(20 * np.log10(-value)))'),
    'crossings at 0 degrees counted': ('loopshape/model.py', '        if value < 0:\n',
        '        if value:\n            value = -abs(value)\n'),
    'narrow peaks missed': ('loopshape/model.py', 'cfg.frequency_points), *near]',
        'cfg.frequency_points)]'),
    'sensitivity peak of the wrong quantity': ('loopshape/model.py', '"sensitivity_peak": float(np.max(np.abs(sensitivity)))',
        '"sensitivity_peak": float(np.max(np.abs(loop * sensitivity)))'),
    'weight does not scale with the target': ('loopshape/model.py', '(s / cfg.sensitivity_peak_max + slow) / (s + .001 * slow)',
        '(s / slow + 1) / (s + .001 * slow)'),
    'corner plants left out': ('loopshape/model.py', 'for i in range(2 ** len(SPREAD)):',
        'for i in range(4):'),
    'random plants all alike': ('loopshape/model.py', 'rng.uniform(-spread, spread)',
        'rng.uniform(-spread, spread) * 0'),
    'random plants not judged': ('loopshape/model.py', 'sum(not m["stable"] for m in metrics)',
        '0'),
    'missed speed not reported': ('loopshape/model.py', '        "speed": (low - w["crossover_min_rad_s"]) / low,\n',
        ''),
    'missed margin not reported': ('loopshape/model.py', '        "gain margin": (cfg.gain_margin_min_db - w["gain_margin_db"]) / max(cfg.gain_margin_min_db, 1),\n',
        ''),
    'best plant taken for the worst': ('loopshape/model.py', '"gain_margin_db": min(m["gain_margin_db"] for m in metrics)',
        '"gain_margin_db": max(m["gain_margin_db"] for m in metrics)'),
    'old narrow search': ('loopshape/model.py', '"pole": (.05 * target, 100 * max',
        '"pole": (8 * target, 100 * max'),
    'step of the wrong size': ('loopshape/model.py', 'np.ones(samples), t)',
        '1.01 * np.ones(samples), t)'),
    'settling time too early': ('loopshape/model.py', 'float(t[outside[-1] + 1])',
        'float(t[outside[0] + 1])'),
    'unsettled response called settled': ('loopshape/model.py', 'if outside[-1] + 1 < len(t) else None',
        'if outside[-1] + 1 < len(t) else float(t[-1])'),
    'short frequency range accepted': ('loopshape/model.py', 'or self.frequency_max_rad_s < 20 * self.target_bandwidth_rad_s',
        ''),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("loopshape", "tests", "examples"):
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
