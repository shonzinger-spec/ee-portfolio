#!/usr/bin/env bash
# Break one rule at a time and require a testbench check to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
mutants = {
    'sine sign lost': ('cordic16.v', 'wire sin_negative = quadrant[1];',
        "wire sin_negative = 1'b0;"),
    'cosine sign wrong': ('cordic16.v', 'quadrant[1] ^ quadrant[0];',
        'quadrant[1];'),
    'angle not folded': ('cordic16.v', "quadrant[0] ? (32'sh40000000 - phase_bam) : phase_bam",
        'phase_bam'),
    'first turn angle slightly off': ('cordic16.v', "0: atan_constant=32'sd536870912;",
        "0: atan_constant=32'sd536900912;"),
    'middle turn angle wrong': ('cordic16.v', "7: atan_constant=32'sd5340245;",
        "7: atan_constant=32'sd5440245;"),
    'late turn angle missing': ('cordic16.v', "12: atan_constant=32'sd166886;",
        "12: atan_constant=32'sd0;"),
    'scale slightly off': ('cordic16.v', "32'sd652032874",
        "32'sd652100874"),
    'result cut off instead of rounded': ('cordic16.v', "(value + 32'sd16384) >>> 15;",
        'value >>> 15;'),
    'full scale wraps': ('cordic16.v', "if (shifted > 32767) q30_to_q15 = 16'sh7fff;\n            else if",
        'if'),
    'result one clock early': ('cordic16.v', 'assign out_valid = valid_pipe[STAGES];',
        'assign out_valid = valid_pipe[STAGES-1];'),
    'gaps in the input ignored': ('cordic16.v', 'valid_pipe[0] <= in_valid;',
        "valid_pipe[0] <= 1'b1;"),
    'reset keeps old work': ('cordic16.v', 'sin_sign_pipe[g+1] <= 0; cos_sign_pipe[g+1] <= 0; valid_pipe[g+1] <= 0;',
        'sin_sign_pipe[g+1] <= 0; cos_sign_pipe[g+1] <= 0; valid_pipe[g+1] <= valid_pipe[g];'),
    'sine sign one clock late': ('cordic16.v', 'signed_y = sin_sign_pipe[STAGES]',
        'signed_y = sin_sign_pipe[STAGES-1]'),
    'always turns one way': ('cordic_stage.v', 'else if (z_in >= 0)',
        "else if (1'b1)"),
    'turn uses the wrong shift': ('cordic_stage.v', 'y_out <= y_in + (x_in >>> SHIFT);',
        'y_out <= y_in + (x_in >>> (SHIFT + 1));'),
    'shift loses the sign': ('cordic_stage.v', 'x_out <= x_in - (y_in >>> SHIFT);',
        'x_out <= x_in - (y_in >> SHIFT);'),
}
def run(file=None, text=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("rtl", "tb", "tests", "scripts"):
            shutil.copytree(root / folder, Path(tmp) / folder)
        if file:
            (Path(tmp) / "rtl" / file).write_text(text)
        return subprocess.run(["sh", "scripts/run_tests.sh"], cwd=tmp, capture_output=True, text=True)
result = run()
if result.returncode:
    sys.exit("FAIL: tests fail before any mutation\n" + result.stdout + result.stderr)
changed = {}
for name, (file, old, new) in mutants.items():
    source = (root / "rtl" / file).read_text()
    assert source.count(old) == 1, name
    changed[name] = file, source.replace(old, new)
with ThreadPoolExecutor(os.cpu_count() or 1) as pool:
    for name, result in zip(mutants, pool.map(lambda name: run(*changed[name]), mutants)):
        output = result.stdout + result.stderr
        # A compile error is not a catch: a testbench check has to report the fault.
        if result.returncode == 0 or not ("FATAL" in output or "FAILED" in output) or "error:" in output:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{output}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
