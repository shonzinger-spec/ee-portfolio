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
    'transistor never saturates': ('sram_snm/model.py', 'across = np.minimum(np.maximum(drain - source, 0.0), over)',
        'across = np.maximum(drain - source, 0.0)'),
    'threshold ignored': ('sram_snm/model.py', 'np.maximum(gate - source - threshold, 0.0)',
        'np.maximum(gate - source, 0.0)'),
    'access transistor missing': ('sram_snm/model.py', 'np.where(bitline >= node, access, -access)',
        '0.0'),
    'access current one way only': ('sram_snm/model.py', 'np.where(bitline >= node, access, -access)',
        'access'),
    'bit lines low while reading': ('sram_snm/model.py', '"read": (v, v, v)',
        '"read": (v, 0.0, 0.0)'),
    'write puts in a 1': ('sram_snm/model.py', '"write": (v, 0.0, v)',
        '"write": (v, v, 0.0)'),
    'larger opening reported': ('sram_snm/model.py', '    snm = min(one, zero)',
        '    snm = max(one, zero)'),
    'diagonal reported instead of the side': ('sram_snm/model.py', 'return max(float(gap.max()), 0.0) / 2, max(float(-gap.min()), 0.0) / 2',
        'return max(float(gap.max()), 0.0) / 2**.5, max(float(-gap.min()), 0.0) / 2**.5'),
    'the two openings swapped': ('sram_snm/model.py', 'return max(float(gap.max()), 0.0) / 2, max(float(-gap.min()), 0.0) / 2',
        'return max(float(-gap.min()), 0.0) / 2, max(float(gap.max()), 0.0) / 2'),
    'unwritable cell not noticed': ('sram_snm/model.py', '    if still_holds(0.0):\n        return 0.0\n',
        ''),
    'write margin searched the wrong way': ('sram_snm/model.py', '(low, middle) if still_holds(middle) else (middle, high)',
        '(middle, high) if still_holds(middle) else (low, middle)'),
    'pull-up mismatch ignored': ('sram_snm/model.py', 'cell.vtp_abs_v + shift[1]',
        'cell.vtp_abs_v'),
    'access mismatch ignored': ('sram_snm/model.py', 'cell.vtn_v + shift[2]',
        'cell.vtn_v'),
    'both inverters share their mismatch': ('sram_snm/model.py', 'bitline_qb, shifts[3:])',
        'bitline_qb, shifts[:3])'),
    'mismatch smaller than stated': ('sram_snm/model.py', 'normal(0.0, sigma_v, (cells, 6))',
        'normal(0.0, 0.5 * sigma_v, (cells, 6))'),
    'margin not divided by its spread': ('sram_snm/model.py', 'return float(np.mean(margins)) / spread if',
        'return float(np.mean(margins)) if'),
    'node capacitance ignored': ('sram_snm/model.py', 'qb + noise_v, q, bitline_q, wordline)) / cell.node_cap_f',
        'qb + noise_v, q, bitline_q, wordline)) / 3e-15'),
    'stored bit read backwards': ('sram_snm/model.py', 'int(q[-1] > qb[-1])',
        'int(q[-1] < qb[-1])'),
    'supply below the thresholds accepted': ('sram_snm/model.py', 'if self.vtn_v + self.vtp_abs_v >= self.vdd_v:',
        'if max(self.vtn_v, self.vtp_abs_v) >= self.vdd_v:'),
    'missing setting accepted': ('sram_snm/model.py', 'if not math.isfinite(value) or value <= 0:',
        'if value <= 0:'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("sram_snm", "tests"):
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
