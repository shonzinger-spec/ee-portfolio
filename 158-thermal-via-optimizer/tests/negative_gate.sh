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
    'via sleeve taken as solid copper': ('thermal_via/model.py', '((c.via_drill_m + 2 * c.via_plating_m) ** 2 - c.via_drill_m**2)',
        '((c.via_drill_m + 2 * c.via_plating_m) ** 2)'),
    'via skips the inner layer': ('thermal_via/model.py', '[(node[:-1, y, x], node[1:, y, x], via_segment_w_k(c)) for x, y in vias]',
        '[(node[:1, y, x], node[-1:, y, x], via_segment_w_k(c) / (c.layer_count - 1)) for x, y in vias]'),
    'via placed with x and y swapped': ('thermal_via/model.py', '[(node[:-1, y, x], node[1:, y, x], via',
        '[(node[:-1, x, y], node[1:, x, y], via'),
    'copper sheet too thin': ('thermal_via/model.py', 'sheet = c.k_copper_w_mk * c.copper_thickness_m',
        'sheet = .9 * c.k_copper_w_mk * c.copper_thickness_m'),
    'board material between layers wrong': ('thermal_via/model.py', 'area * (c.layer_count - 1) / c.board_thickness_m\n    edges',
        'area / c.board_thickness_m\n    edges'),
    'no cooling on top': ('thermal_via/model.py', 'outside[node[0]] += c.top_convection_w_m2k * area',
        'outside[node[0]] += 0 * area'),
    'bottom cooling wrong': ('thermal_via/model.py', 'outside[node[-1]] += c.chassis_contact_w_m2k',
        'outside[node[-1]] += 1.02 * c.chassis_contact_w_m2k'),
    'heat lost on the way in': ('thermal_via/model.py', '= c.power_w / (c.pad_x_cells * c.pad_y_cells)',
        '= .99 * c.power_w / (c.pad_x_cells * c.pad_y_cells)'),
    'coolest place reported as hottest': ('thermal_via/model.py', 'float(rise[heat > 0].max())',
        'float(rise[heat > 0].min())'),
    "chip's own resistance forgotten": ('thermal_via/model.py', 'pad + c.power_w * c.junction_to_pad_k_w',
        'pad'),
    'two vias may share a hole': ('thermal_via/model.py', 'if len(set(vias)) != len(vias) or any',
        'if any'),
    'quick search forgets vias influence each other': ('thermal_via/model.py', 'own = self.response[rows[:, :, None], rows[:, None, :]] - np.einsum',
        'own = self.response[rows[:, :, None], rows[:, None, :]] - 0 * np.einsum'),
    "quick search ignores the via's own resistance": ('thermal_via/model.py', 'self.resistance = np.eye(len(self.d0)) / via_segment_w_k(c)',
        'self.resistance = .5 * np.eye(len(self.d0)) / via_segment_w_k(c)'),
    'worst place chosen': ('thermal_via/model.py', 'np.argmin(np.round(hot, 9))',
        'np.argmax(np.round(hot, 9))'),
    'distance between vias ignored': ('thermal_via/model.py', '< c.via_spacing_m - 1e-9',
        '< 0'),
    'vias never moved': ('thermal_via/model.py', 'if value < best - 1e-6:',
        'if False:'),
    'search looks only at the hottest spot': ('thermal_via/model.py', 'for sharpness in (10.0, 40.0, math.inf):',
        'for sharpness in (math.inf,):'),
    'search outside the allowed area': ('thermal_via/model.py', 'for y in _centre(c.ny, c.search_cells) for x in _centre(c.nx, c.search_cells)]',
        'for y in _centre(c.ny, c.search_cells) for x in range(c.search_cells)]'),
    'even pattern not even': ('thermal_via/model.py', '(i + .5) * width / side',
        'i * width / side'),
    'part of a via accepted': ('thermal_via/model.py', 'if f.type == "int" and not isinstance(value, int):',
        'if False:'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("thermal_via", "tests", "examples"):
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
