#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "droop/model.py").read_text()
mutants = {
    'frequency droop removed': ('p_ref-(freq-grid.nominal_hz)/mp',
        'p_ref'),
    'voltage droop removed': ('q_ref-(volt-grid.nominal_v_pu)/nq',
        'q_ref'),
    'voltage droop reversed': ('q_ref-(volt-grid.nominal_v_pu)/nq',
        'q_ref+(volt-grid.nominal_v_pu)/nq'),
    'damping removed': ('-load_p-grid.damping_mw_per_hz*(freq-grid.nominal_hz)',
        '-load_p'),
    'inertia ignored': ('surplus/grid.inertia_mw_s_per_hz',
        'surplus/12.0'),
    'active-power limit removed': ('(np.clip(p_droop(freq),*p_lim)-p)',
        '(p_droop(freq)-p)'),
    'reactive-power limit removed': ('(np.clip(q_droop(volt),*q_lim)-q)',
        '(q_droop(volt)-q)'),
    'no trips at all': ('events=events,',
        ''),
    'no underfrequency trip': ('y[-2]-grid.trip_low_hz',
        '1.0'),
    'no overfrequency trip': ('grid.trip_high_hz-y[-2]',
        '1.0'),
    'no undervoltage trip': ('y[-1]-grid.trip_low_v_pu',
        '1.0'),
    'no overvoltage trip': ('grid.trip_high_v_pu-y[-1]',
        '1.0'),
    'keeps running after a trip': ('        if trip_time is None:\n            sol',
        '        if True:\n            sol'),
    'limit not reported': ("at_limit.append(f'{g.name} active power')",
        'pass'),
    'reactive load step ignored': ('load_q+=changes[start].delta_q_mvar',
        'load_q+=0'),
    'load change saved one row late': ('times.pop();states.pop();loads.pop()',
        't_eval,block=t_eval[1:],block[1:]'),
    'missing system setting accepted': ("if not all(math.isfinite(v) for k,v in vars(self).items() if k!='generators')",
        'if False'),
    'missing generator setting accepted': ('if not all(math.isfinite(v) for v in vars(self).values() if not isinstance(v,str))',
        'if False'),
    'missing load step accepted': ('if not all(math.isfinite(v) for s in ordered for v in vars(s).values())',
        'if False'),
    'unbalanced start accepted': ('-self.base_load_mvar)>1e-6',
        '-self.base_load_mvar)>1e6'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("droop", "examples", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "droop/model.py").write_text(text)
        return subprocess.run([sys.executable, "-B", "-m", "pytest", "-qx", "-p", "no:cacheprovider", "tests"], cwd=tmp,
                              env={**os.environ, "PYTHONPATH": tmp}, capture_output=True, text=True)
result = run(source)
if result.returncode:
    sys.exit("FAIL: tests fail before any mutation\n" + result.stdout + result.stderr)
for name, (old, new) in mutants.items():
    assert source.count(old) == 1, name
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 1)) as pool:
    results = pool.map(lambda name: run(source.replace(*mutants[name])), mutants)
    for name, result in zip(mutants, results):
        if result.returncode != 1 or "\nFAILED " not in result.stdout or "\nERROR " in result.stdout:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}{result.stderr}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
