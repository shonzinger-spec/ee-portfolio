#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "opamp_model/generic_opamp.sub").read_text()
mutants = {
    'shaping resistor adds noise': ('RPOLE2 N2 N2F {RPOLE} noisy=0',
        'RPOLE2 N2 N2F {RPOLE}'),
    'both inputs carry the full noise': ('RNOISEP INP NIP {EN*EN/(8*',
        'RNOISEP INP NIP {EN*EN/(4*'),
    'rejection error does not rise': ('+V(CMH)/10',
        ''),
    'rejection missing': ('+V(CM)/CMRR',
        ''),
    'offset missing': ('+VOS+',
        '+'),
    'bias current reversed at one input': ('BIBN INM 0 I={IBIAS}',
        'BIBN INM 0 I={-IBIAS}'),
    'bias current missing at the other': ('BIBP INP 0 I={IBIAS}',
        'BIBP INP 0 I=0'),
    'gain wrong': ('RPOLE1 N1F 0 {RPOLE} noisy=0',
        'RPOLE1 N1F 0 {RPOLE/2} noisy=0'),
    'first pole moved': ('CPOLE1 N1F 0 {1/(2*PI*FP1*RPOLE)}',
        'CPOLE1 N1F 0 {0.5/(2*PI*FP1*RPOLE)}'),
    'second pole missing': ('CPOLE2 N2F 0 {1/(2*PI*FP2*RPOLE)}',
        'CPOLE2 N2F 0 {0.01/(2*PI*FP2*RPOLE)}'),
    'slow recovery from overload': ('BHOLD N1F 0 I=max',
        'BHOLD N1F 0 I=0*max'),
    'slew rate doubled': ('BGM 0 N1F I={SR/',
        'BGM 0 N1F I={2*SR/'),
    'no headroom at the top': ('V(VN)+VHEAD),V(VP)-VHEAD)',
        'V(VN)+VHEAD),V(VP))'),
    'no headroom at the bottom': ('max(V(N3),V(VN)+VHEAD)',
        'max(V(N3),V(VN))'),
    'current limit doubled': ('BDRV NI 0 V={IMAX}*tanh((V(NDRV)-V(OUT))*{1/(ROUT*IMAX)})',
        'BDRV NI 0 V={2*IMAX}*tanh((V(NDRV)-V(OUT))*{1/(2*ROUT*IMAX)})'),
    'output resistance ignored': ('*{1/(ROUT*IMAX)})',
        '*{10/(ROUT*IMAX)})'),
    'sourced current not taken from the supply': ('BSRC VP OUT',
        'BSRC 0 OUT'),
    'sunk current not returned to the supply': ('BSNK OUT VN',
        'BSNK OUT 0'),
    'dead zone at zero current': ('BSRC VP OUT I=(sqrt(V(NI)*V(NI)+1e-10)+V(NI))/2',
        'BSRC VP OUT I=max(V(NI),0)'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("opamp_model", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "opamp_model/generic_opamp.sub").write_text(text)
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
