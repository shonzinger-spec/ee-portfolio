#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "deadbeat/model.py").read_text()
mutants = {
    'brakes too late': ('(np.sqrt(d*(d+8*abs(y)))-d)/2',
        '(np.sqrt(d*(d+12*abs(y)))-d)/2'),
    'brakes too early': ('(np.sqrt(d*(d+8*abs(y)))-d)/2',
        '(np.sqrt(d*(d+4*abs(y)))-d)/2'),
    'half-step correction missing': ('z=state[0]-.5*h*state[1]-position_ref',
        'z=state[0]-position_ref'),
    'only the linear law': ('        wanted=limited_request(position_ref,x,cfg)',
        '        wanted=raw'),
    'position gain wrong': ('[1.0/(t*t),1.5/t]',
        '[.9/(t*t),1.5/t]'),
    'velocity gain wrong': ('[1.0/(t*t),1.5/t]',
        '[1.0/(t*t),1.4/t]'),
    'axis moves with the unlimited request': ('x=A@x+B[:,0]*u["applied_acceleration"]',
        'x=A@x+B[:,0]*u["raw_acceleration"]'),
    'limit exceeded': ('np.rint(wanted/cfg.acceleration_limit*limit),-limit,limit)',
        'np.rint(wanted/cfg.acceleration_limit*limit),-2*limit,2*limit)'),
    'DAC rounds down': ('np.rint(wanted',
        'np.floor(wanted'),
    'saturation misreported': ('abs(raw)>cfg.acceleration_limit',
        'abs(raw)>2*cfg.acceleration_limit'),
    'rows one step late': ('        rows.append((k*cfg.sample_time_s,ref,x[0],x[1],',
        '        rows.append((k*cfg.sample_time_s,ref,*(A@x+B[:,0]*u["applied_acceleration"]),'),
    'reference one step late': ('np.searchsorted(starts,k,side="right")',
        'max(1,np.searchsorted(starts,k,side="left"))'),
    'overshoot not reported': ('float(max(0.0,past.max()))',
        '0.0'),
    'unfinished move reported as settled': ('settled if settled<len(good) else None',
        'settled'),
    'mean reported as RMS': ('float(np.sqrt(np.mean(err**2)))',
        'float(np.mean(np.abs(err)))'),
    'segment at the end accepted': ('if segments[-1]["start_s"]>=cfg.duration_s:',
        'if segments[-1]["start_s"]>cfg.duration_s:'),
    'invalid state accepted': ('not np.isfinite(x).all() or ',
        ''),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("deadbeat", "tests", "examples"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "deadbeat/model.py").write_text(text)
        return subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-f", "-s", "tests"], cwd=tmp,
                              env={**os.environ, "PYTHONPATH": tmp}, capture_output=True, text=True)
result = run(source)
if result.returncode:
    sys.exit("FAIL: tests fail before any mutation\n" + result.stdout + result.stderr)
for name, (old, new) in mutants.items():
    assert source.count(old) == 1, name
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 1)) as pool:
    results = pool.map(lambda name: run(source.replace(*mutants[name])), mutants)
    for name, result in zip(mutants, results):
        if "FAIL:" not in result.stderr or "ERROR:" in result.stderr:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}{result.stderr}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
