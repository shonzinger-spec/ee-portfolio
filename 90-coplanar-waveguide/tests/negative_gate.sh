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
    'impedance scaled': ('cpw/model.py', 'z_air = (ETA0_OHM / 2.0) / denominator',
        'z_air = (ETA0_OHM / 2.1) / denominator'),
    'narrow ground ignored': ('cpw/model.py', ' * math.sqrt((1.0 - k2*k2) / (1.0 - k_inf*k_inf*k2*k2))',
        ''),
    'ground counted on one side': ('cpw/model.py', '2.0 * geometry.coplanar_ground_width_mm',
        '1.0 * geometry.coplanar_ground_width_mm'),
    'copper thickness counted twice': ('cpw/model.py', 'd = geometry.copper_thickness_mm / g',
        'd = 2.0 * geometry.copper_thickness_mm / g'),
    'copper edge filled with board material': ('cpw/model.py', 'geometry.relative_permittivity*q3 + d)',
        'geometry.relative_permittivity*(q3 + d))'),
    'board height wrong': ('cpw/model.py', 'math.tanh(math.pi * w / (4.0*h))',
        'math.tanh(math.pi * w / (5.0*h))'),
    'elliptic integral stops early': ('cpw/elliptic.py', 'if abs(a - b) <= tolerance * a:',
        'if abs(a - b) <= 1e-2 * a:'),
    'field solver ignores the board': ('cpw/field.py', 'cell[:, (y[:-1] + y[1:]) / 2 < height] = permittivity',
        'pass'),
    'field solver has no copper thickness': ('cpw/field.py', 'g.substrate_height_mm, g.copper_thickness_mm',
        'g.substrate_height_mm, 0.0'),
    'field solver counts one half only': ('cpw/field.py', 'return 2.0 * float',
        'return 1.0 * float'),
    'field solver has no ground beside the trace': ('cpw/field.py', '(layer & (xx > slot_end - near) & (xx < slot_end + g.coplanar_ground_width_mm + near)) \\\n        | ',
        ''),
    'size search goes the wrong way': ('cpw/model.py', '            lo = middle\n        else:\n            hi = middle',
        '            hi = middle\n        else:\n            lo = middle'),
    'unreachable target returns a size anyway': ('cpw/model.py', '    if at_lo * at_hi > 0:',
        '    if False:'),
    'field correction reversed': ('cpw/__main__.py', 'aim *= target_ohm / field_solution',
        'aim /= target_ohm / field_solution'),
    'no warning when the formula is off': ('cpw/__main__.py', 'if abs(difference) > FORMULA_LIMIT_PERCENT:',
        'if False:'),
    'etching leaves the gap unchanged': ('cpw/model.py', 'gap_mm=geometry.gap_mm - e * t.etch_mm',
        'gap_mm=geometry.gap_mm'),
    'board height tolerance ignored': ('cpw/model.py', '(1 + h * t.height_fraction)',
        '(1 + 0 * h)'),
    'permittivity tolerance ignored': ('cpw/model.py', 'geometry.relative_permittivity + p * t.permittivity',
        'geometry.relative_permittivity'),
    'missing tolerance accepted': ('cpw/model.py', 'if not all(math.isfinite(v) and v >= 0 for v',
        'if not all(True for v'),
    'missing setting accepted': ('cpw/model.py', 'if not all(math.isfinite(v) for v in values):',
        'if False:'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("cpw", "tests"):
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
