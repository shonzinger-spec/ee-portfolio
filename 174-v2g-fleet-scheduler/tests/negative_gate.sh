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
    'charging without loss': ('v2g/model.py', 'into, out = c.charge_efficiency * dt,',
        'into, out = dt,'),
    'feeding back loses nothing': ('v2g/model.py', '-dt / c.discharge_efficiency\n',
        '-dt\n'),
    'wear counted only for charging': ('v2g/model.py', 'np.tile(c.wear_cost_per_kwh - prices, n)',
        'np.tile(-prices, n)'),
    'battery limit per car ignored': ('v2g/model.py', 'fleet.throughput_limit_kwh,\n',
        'fleet.throughput_limit_kwh + 1e9,\n'),
    'battery may be overfilled': ('v2g/model.py', 'c.max_soc * capacity - start',
        '1.5 * capacity - start'),
    'battery may be emptied': ('v2g/model.py', 'start - c.min_soc * capacity',
        'start'),
    'target ignored': ('v2g/model.py', '(fleet.initial_soc - fleet.target_soc) * fleet.capacity_kwh, ',
        '(1 + fleet.initial_soc - fleet.target_soc) * fleet.capacity_kwh, '),
    'import limit ignored': ('v2g/model.py', 'np.full(t, c.import_limit_kw), np',
        'np.full(t, 1e9), np'),
    'export limit ignored': ('v2g/model.py', 'np.full(t, c.export_limit_kw)]',
        'np.full(t, 1e9)]'),
    'charging while away': ('v2g/model.py', '(connected * fleet.charge_limit_kw[:, None])',
        '(1 * np.ones_like(connected) * fleet.charge_limit_kw[:, None])'),
    'feeding back while away': ('v2g/model.py', '(connected * fleet.discharge_limit_kw[:, None])',
        '(1 * np.ones_like(connected) * fleet.discharge_limit_kw[:, None])'),
    'step length forgotten in the limit per car': ('v2g/model.py', 'dt * sparse.hstack([per_car, per_car])',
        'sparse.hstack([per_car, per_car])'),
    'hours taken as steps': ('v2g/model.py', 'step = getattr(fleet, name) / c.dt_hours',
        'step = getattr(fleet, name) / 1.0'),
    'sales not counted': ('v2g/model.py', 'bought - sold + throughput',
        'bought + throughput'),
    'wear not counted': ('v2g/model.py', 'bought - sold + throughput * c.wear_cost_per_kwh',
        'bought - sold'),
    'cars that leave first wait': ('v2g/model.py', 'np.argsort(fleet.departure_hour, kind="stable")',
        'np.argsort(-fleet.departure_hour, kind="stable")'),
    'connection limit ignored when charging at once': ('v2g/model.py', 'np.clip(c.import_limit_kw - before, 0, wish)',
        'wish'),
    'loss ignored when charging at once': ('v2g/model.py', '* fleet.capacity_kwh / c.charge_efficiency  # from',
        '* fleet.capacity_kwh  # from'),
    'unready cars reported as ready': ('v2g/model.py', '>= need - 1e-6',
        '>= 0'),
    'case without export still exports': ('v2g/model.py', 'discharge_limit_kw=np.zeros(fleet.count)',
        'discharge_limit_kw=fleet.discharge_limit_kw'),
    'peak not held': ('v2g/model.py', 'import_limit_kw=min(c.import_limit_kw, float(once["grid_import_kw"].max()))',
        'import_limit_kw=c.import_limit_kw'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("v2g", "tests", "examples"):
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
