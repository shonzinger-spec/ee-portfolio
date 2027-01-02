#!/usr/bin/env bash
# Break one rule at a time and require a test check to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "src/q16_ekf.c").read_text()
mutants = {
    'results not rounded': ('  if (rest >= divisor - rest) whole++;\n  else if (-rest >= divisor + rest) whole--;\n',
        ''),
    'large results not limited': ('  if (v > INT32_MAX) { if (sat) (*sat)++; return INT32_MAX; }\n',
        ''),
    'large negative results not limited': ('  if (v < INT32_MIN) { if (sat) (*sat)++; return INT32_MIN; }\n',
        ''),
    'limits not counted': ('if (v > INT32_MAX) { if (sat) (*sat)++;',
        'if (v > INT32_MAX) {'),
    'division sign lost': ('{ n = -n; d = -d; }',
        '{ d = -d; }'),
    'fraction bits lost in the inverse': ('bit < 16; bit++) {\n    rest *= 2;\n    q = q * 2 + (rest >= d);',
        'bit < 16; bit++) {\n    rest *= 2;\n    q = q * 2 + (rest >= d && bit < 8);'),
    'last bit of a ratio not rounded': ('  if (rest * 2 >= d) q++;\n',
        ''),
    'inverse has the wrong sign': ('r.a[0][1] = ratio(-(int64_t)',
        'r.a[0][1] = ratio((int64_t)'),
    'inverse that does not fit accepted': ('  if (lost) return false;\n  *o = r;',
        '  *o = r;'),
    'drift left out of the prediction': ('xp[0] = q16_add(e->x[0], e->x[1], s);',
        'xp[0] = e->x[0];'),
    'process noise left out': ('transpose(f), s), e->q, s);',
        'transpose(f), s), (q16_mat2_t){{{0, 0}, {0, 0}}}, s);'),
    'slope halved': ('rounded(xp[0], Q16_EKF_CURVE / 2)',
        'rounded(xp[0], Q16_EKF_CURVE)'),
    'curve left out of the prediction': ('q16_add(xp[1], fit(rounded((int64_t)xp[0] * xp[0], (int64_t)Q16_ONE * Q16_EKF_CURVE), s), s)',
        'xp[1]'),
    'square stored before it is divided': ('fit(rounded((int64_t)xp[0] * xp[0], (int64_t)Q16_ONE * Q16_EKF_CURVE), s)',
        'fit(q16_mul(xp[0], xp[0], s) / Q16_EKF_CURVE, s)'),
    'measurement noise left out': ('cov = add(multiply(h, ph, s), e->r, s);',
        'cov = multiply(h, ph, s);'),
    'second channel ignored': ('gain.a[i][1], residual[1], s), s);',
        '0, residual[1], s), s);'),
    'noise left out of the new covariance': ('multiply(multiply(gain, e->r, s), transpose(gain), s), s);',
        '(q16_mat2_t){{{0, 0}, {0, 0}}}, s);'),
    'covariance not made symmetric': ('  p.a[0][1] = p.a[1][0] = (q16_t)(((int64_t)p.a[0][1] + p.a[1][0]) / 2);\n',
        ''),
    'clipped step reported as good': ('  if (lost) return false;\n  e->x[0]',
        '  e->x[0]'),
    'matrix without inverse used': ('if (det <= 0) { e->saturations += lost; return false; }',
        'if (!det) det = 1;'),
    'first reading ignored': ('  e->x[0] = offset;',
        '  (void)offset;'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("src", "include", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder)
        (Path(tmp) / "src/q16_ekf.c").write_text(text)
        build = subprocess.run(["cc", "-std=c11", "-O2", "-Iinclude", "src/q16_ekf.c", "tests/test_ekf.c", "-lm", "-o", "t"], cwd=tmp, capture_output=True, text=True)
        if build.returncode:
            sys.exit("FAIL: does not compile\n" + build.stderr)
        return subprocess.run(["./t"], cwd=tmp, capture_output=True, text=True, timeout=120)
if run(source).returncode:
    sys.exit("FAIL: tests fail before any mutation")
for name, (old, new) in mutants.items():
    assert source.count(old) == 1, name
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
    for name, result in zip(mutants, pool.map(lambda m: run(source.replace(*m)), mutants.values())):
        if result.returncode != 1 or "FAIL line" not in result.stdout:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}{result.stderr}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
