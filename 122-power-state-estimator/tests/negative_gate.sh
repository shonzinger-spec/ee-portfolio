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
    'line charging ignored': ('psse/model.py', '1j * br.b / 2',
        '0j'),
    'line charging counted double': ('psse/model.py', '1j * br.b / 2',
        '1j * br.b'),
    'far end read as near end': ('psse/model.py', 'return m.f, self.ends[fits[0]][m.f]',
        'return m.f, self.ends[fits[0]][self.branches[fits[0]].f]'),
    'parallel lines mixed up': ('psse/model.py', 'if len(fits) != 1:',
        'if not fits:'),
    'reactive power has the wrong sign': ('psse/model.py', 'power.real if m.kind[0] == "p" else power.imag',
        'power.real if m.kind[0] == "p" else -power.imag'),
    'current not conjugated': ('psse/model.py', 'power = phasor[bus] * np.conj(current)',
        'power = phasor[bus] * current'),
    'half of the slope missing': ('psse/model.py', 'power_slope = change[bus] * np.conj(current) + ',
        'power_slope = '),
    'all readings trusted equally': ('psse/model.py', 'sigma = np.sqrt([m.variance for m in measurements])',
        'sigma = np.full(len(measurements), 0.01)'),
    'residual not scaled by what it can show': ('psse/model.py', '(sigma[checked] * np.sqrt(visible[checked]))',
        'sigma[checked]'),
    'unconfirmed readings not named': ('psse/model.py', 'if not checked[i]])',
        'if False])'),
    'threshold too high': ('psse/model.py', 'if worst <= threshold:',
        'if worst <= 1.2 * threshold:'),
    'rejection limit ignored': ('psse/model.py', 'if len(rejected) < max_rejections and',
        'if'),
    'one of two equal suspects removed': ('psse/model.py', 'and len(equal) == 1:',
        'and equal:'),
    'wrong reading removed': ('psse/model.py', 'rest = active[:equal[0]] + active[equal[0] + 1:]',
        'rest = active[1:]'),
    'unsettled readings not named': ('psse/model.py', 'for i in range(len(active)) if fit[i] > threshold]',
        'for i in range(0)]'),
    'no answer goes unnoticed': ('psse/model.py', '        raise ConvergenceError(f"no answer',
        '        str(f"no answer'),
    'steps never shortened': ('psse/model.py', 'if float(new @ new) <= cost * (1 + 1e-9) + 1e-12:',
        'if True:'),
    'angles not compared around the circle': ('psse/model.py', '    r[angles] = (r[angles] + np.pi) % (2 * np.pi) - np.pi\n',
        ''),
    'very loose answers accepted': ('psse/model.py', '> LOOSEST:',
        '> 1e9:'),
    'undetermined state accepted': ('psse/model.py', 'tol=1e-8) < grid.state_size:',
        'tol=1e-8) < 0:'),
    'missing reading accepted': ('psse/model.py', 'if not math.isfinite(m.value):',
        'if False:'),
    'unconnected bus accepted': ('psse/model.py', 'if len(reached) != n_bus:',
        'if False:'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("psse", "tests", "examples"):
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
