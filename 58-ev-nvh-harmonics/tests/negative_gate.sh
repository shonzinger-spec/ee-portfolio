#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "motornvh/model.py").read_text()
mutants = {
    'saturation has the wrong sign': ('iq - cfg.torque_saturation_nm_per_a3 * iq**3',
        'iq + cfg.torque_saturation_nm_per_a3 * iq**3'),
    'force does not level off': ('share = iq**2 / (1.0 + (iq /',
        'share = iq**2 / (1.0 + 0 * (iq /'),
    'injection ignores its own effect': ('for _ in range(40):',
        'for _ in range(1):'),
    'force ignores the injected current': ('ripple_torque(actual, theta, c) +',
        'ripple_torque(request, theta, c) +'),
    'controller told the force ignores it': ('left = ripple_torque(total, theta, cfg) +',
        'left = ripple_torque(iq, theta, cfg) +'),
    'delay not allowed for': ('np.exp(-s * period) * hold /',
        'hold /'),
    'hold not allowed for': ('* hold /',
        '* 1 /'),
    'current loop not allowed for': ('/ (1 + s * cfg.current_loop_tau_s))',
        '/ 1)'),
    'current loop instant': ('keep = math.exp(-dt / c.current_loop_tau_s)',
        'keep = 0.0'),
    'command acts at once': ('[:, :-1]\n        # Keep',
        '[:, 1:]\n        # Keep'),
    'no limit in reverse': ('c.q_current_limit_a + request[now])',
        'np.inf)'),
    'no limit forward': ('np.where(total > 0, c.q_current_limit_a - request[now],',
        'np.where(total > 0, np.inf,'),
    'angle error ignored': (' + np.radians(e.angle_deg)',
        ''),
    'force error ignored': ('c.force_harmonic_6_n_per_a2 * (1 + e.amplitude)',
        'c.force_harmonic_6_n_per_a2'),
    'loop error ignored': ('c.current_loop_tau_s * (1 + e.current_loop_tau)',
        'c.current_loop_tau_s'),
    'mount barely damped': ('-2 * cfg.mount_damping_ratio * wn',
        '-0.2 * cfg.mount_damping_ratio * wn'),
    'mount stiffness wrong': ('-wn**2,',
        '-0.9 * wn**2,'),
    'spectrum half size': ('return float(2 * abs(',
        'return float(1 * abs('),
    'vibration reduction copied from torque': ('change("mount_acceleration_rms_m_s2")',
        'change("torque_ripple_rms_nm")'),
    'missing setting accepted': ('            if not math.isfinite(getattr(self, field.name)):',
        '            if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("motornvh", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "motornvh/model.py").write_text(text)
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
