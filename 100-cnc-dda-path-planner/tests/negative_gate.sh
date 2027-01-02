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
    'steps lag behind the line': ('cncdda/planner.py', 'accum={name:master//2 for name in names}',
        'accum={name:0 for name in names}'),
    'motors only turn forwards': ('cncdda/planner.py', 'direction={name:(1 if deltas[name]>0 else -1 if deltas[name]<0 else 0) for name in names}',
        'direction={name:(1 if deltas[name] else 0) for name in names}'),
    'direction not written': ('cncdda/planner.py', 'event_dirs={name:direction[name] for name in pulses}',
        'event_dirs={name:1 for name in pulses}'),
    'uneven pulses too fast': ('cncdda/planner.py', 'evenness=(master//steps)*steps/master if steps>1 else 1.0',
        'evenness=1.0'),
    'axis limit ignored': ('cncdda/planner.py', '                feed=min(feed,cap)',
        '                feed=feed'),
    'axis slowed more than needed': ('cncdda/planner.py', 'cap=axis.max_speed_units_s*distance/component*evenness',
        'cap=0.9*axis.max_speed_units_s*distance/component*evenness'),
    'machine feed limit ignored': ('cncdda/planner.py', 'feed=min(feed_units_s,machine.max_feed_units_s)',
        'feed=feed_units_s'),
    'machine acceleration limit ignored': ('cncdda/planner.py', 'accel=min(accel,path_acceleration_units_s2)',
        'accel=path_acceleration_units_s2'),
    'gentler acceleration ignored': ('cncdda/planner.py', 'accel=min(accel,path_acceleration_units_s2)',
        'pass'),
    'short move too fast': ('cncdda/planner.py', 'math.sqrt(distance/acceleration))',
        'math.sqrt(2*distance/acceleration))'),
    'steady part too short': ('cncdda/planner.py', 'cruise_distance=max(0.0,distance-2*d_acc)',
        'cruise_distance=max(0.0,distance-3*d_acc)'),
    'speeding up timed wrongly': ('cncdda/planner.py', 'return math.sqrt(2.0*position/acceleration) if position else 0.0',
        'return math.sqrt(1.8*position/acceleration) if position else 0.0'),
    'steady speed timed wrongly': ('cncdda/planner.py', 'return t_acc+(position-d_acc)/peak',
        'return t_acc+(position-d_acc)/(1.1*peak)'),
    'slowing down timed wrongly': ('cncdda/planner.py', 'return total-math.sqrt(max(0.0,2.0*',
        'return total-math.sqrt(max(0.0,1.8*'),
    'segments overlap': ('cncdda/planner.py', '        elapsed+=total\n',
        '        elapsed+=0.9*total\n'),
    'halves rounded to even': ('cncdda/planner.py', 'return (1 if scaled>=0 else -1)*math.floor(abs(scaled)+0.5)',
        'return round(scaled)'),
    'line error hidden': ('cncdda/planner.py', 'tuple(active),worst/master))',
        'tuple(active),0.0))'),
    'reported speed wrong': ('cncdda/planner.py', 'speeds[axis.name]=1/(closest*axis.steps_per_unit)',
        'speeds[axis.name]=1/closest'),
    'travel limit ignored': ('cncdda/planner.py', 'if not axis.minimum<=p[axis.name]<=axis.maximum:',
        'if False:'),
    'reduced request not reported': ('cncdda/io.py', 'path_acceleration_units_s2>machine.max_path_acceleration_units_s2:',
        'False:'),
    'missing setting accepted': ('cncdda/planner.py', 'if not math.isfinite(feed_units_s) or feed_units_s<=0:',
        'if feed_units_s<=0:'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("cncdda", "tests"):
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
