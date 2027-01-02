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
    'layers ignored': ('interconnect/solver.py', 'layer.relative_permittivity if relative_override is None\n',
        '1.0 if relative_override is None\n'),
    'layer boundary one row off': ('interconnect/solver.py', 'cell[row(layer.y_min_um):row(layer.y_max_um),:]',
        'cell[row(layer.y_min_um)+1:row(layer.y_max_um)+1,:]'),
    'links along a boundary take one layer only': ('interconnect/solver.py', 'across[:-1]+=cell/2;across[1:]+=cell/2',
        'across[:-1]+=cell'),
    'wire drawn one cell too small': ('interconnect/solver.py', 'row(c.x_min_um):row(c.x_max_um)+1]',
        'row(c.x_min_um):row(c.x_max_um)]'),
    'charge overestimated': ('interconnect/solver.py', 'charge=matrix@voltage',
        'charge=1.05*matrix@voltage'),
    'wrong constant': ('interconnect/solver.py', 'EPS0=8.8541878128e-12',
        'EPS0=8.0e-12'),
    'inductance doubled': ('interconnect/solver.py', 'inductance=MU0*EPS0*np',
        'inductance=2*MU0*EPS0*np'),
    'inductance from the filled line': ('interconnect/solver.py', 'relative_override=1.0)',
        'relative_override=None)'),
    'resistance uses the wrong area': ('interconnect/solver.py', '((c.x_max_um-c.x_min_um)*(c.y_max_um-c.y_min_um)*1e-12)',
        '((c.x_max_um-c.x_min_um)**2*1e-12)'),
    'larger box moves the wires off centre': ('interconnect/solver.py', 'x_min_um=c.x_min_um+extra,x_max_um=c.x_max_um+extra',
        'x_min_um=c.x_min_um,x_max_um=c.x_max_um'),
    'touching wires accepted': ('interconnect/solver.py', 'if any(np.any(mask&other) for other in masks):',
        'if False:'),
    'resistance left out of the netlist': ('interconnect/io.py', 'if resistance[i]>0:',
        'if False:'),
    'netlist coupling wrong': ('interconnect/io.py', '/np.sqrt(self_l[i]*self_l[j])',
        '/self_l[i]'),
    'all capacitance at the ends counted fully': ('interconnect/io.py', '0.5 if k in (0,sections) else 1.0',
        '1.0'),
    'capacitance to ground counts the neighbours': ('interconnect/io.py', 'float(np.sum(result.capacitance_f_per_m[i,:]))*share',
        'float(result.capacitance_f_per_m[i,i])*share'),
    'capacitance between wires doubled': ('interconnect/io.py', '-float(result.capacitance_f_per_m[i,j])*share',
        '-2*float(result.capacitance_f_per_m[i,j])*share'),
    'line length wrong': ('interconnect/io.py', 'length_m=length_mm*1e-3',
        'length_m=length_mm*1e-2'),
    'sensitivity hidden': ('interconnect/io.py', '100*np.max(np.abs(c-base)/np.abs(base))',
        '0.0*np.max(np.abs(c-base)/np.abs(base))'),
    'no warning about a small box': ('interconnect/io.py', 'if row["largest_change_percent"]>5]',
        'if False]'),
    'resistivity in the file ignored': ('interconnect/io.py', 'data.get("resistivity_ohm_m",1.72e-8)',
        '3e-8'),
    'missing setting accepted': ('interconnect/solver.py', 'if not math.isfinite(self.resistivity_ohm_m) or self.resistivity_ohm_m<0:',
        'if self.resistivity_ohm_m<0:'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("interconnect", "tests"):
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
