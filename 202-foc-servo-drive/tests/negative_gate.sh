#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "foc_servo.py").read_text()
mutants = {
    'no correction for a steady load': ('position_integral_nm += config',
        'position_integral_nm += 0 * config'),
    'integral winds up at the limit': ('if not (limited and position_error * feedback_torque > 0.0):',
        'if True:'),
    'table copied from the true disturbance': ('    angles = angles + np.radians(config.table_angle_error_deg)\n',
        ''),
    'table size error ignored': ('(1.0 + config.table_gain_error) *',
        '1.0 *'),
    'no look-ahead': ('theta_rad + omega_rad_s / config.current_bandwidth_rad_s',
        'theta_rad'),
    'table subtracted instead of added': ('(feedback_torque + cogging_ff)',
        '(feedback_torque - cogging_ff)'),
    'trace one step late': ('data["position_rad"][index] = theta_rad',
        'data["position_rad"][index] = theta_rad + dt * omega_rad_s'),
    'reluctance torque reversed': ('(config.inductance_d_h - config.inductance_q_h)',
        '(config.inductance_q_h - config.inductance_d_h)'),
    'd-axis coupling reversed': ('        + electrical_speed_rad_s * config.inductance_q_h * iq_a\n    )',
        '        - electrical_speed_rad_s * config.inductance_q_h * iq_a\n    )'),
    'no acceleration feed-forward': ('scenario.inertia_kg_m2 * command_acceleration',
        '0.0'),
    'no friction feed-forward': ('                + config.viscous_damping_nm_per_rad_s * command_velocity\n',
        ''),
    'weak damping': ('config.position_kd_nm_s_per_rad * (command',
        '0.2 * config.position_kd_nm_s_per_rad * (command'),
    'd-axis current not controlled': ('id_error = -id_a',
        'id_error = 0.0'),
    'velocity profile wrong': ('30.0*u**2 - 60.0*u**3',
        '30.0*u**2 - 6.0*u**3'),
    'acceleration profile wrong': ('60.0*u - 180.0*u**2',
        '60.0*u - 18.0*u**2'),
    'friction missing from the motor': ('            - config.viscous_damping_nm_per_rad_s * omega_rad_s\n',
        ''),
    'payload ignored by the motor': (') / scenario.inertia_kg_m2\n',
        ') / 0.0008\n'),
    'error reported at twice its size': ('(command_position - theta_rad) * config.screw_pitch',
        '(command_position - theta_rad) * 2 * config.screw_pitch'),
    'voltage limit ignored': ('vq = vq_raw * scale',
        'vq = vq_raw'),
    'limiting miscounted': ('saturation_samples += 1',
        'saturation_samples += 2'),
    'current limit ignored': ('-config.max_current_a, config.max_current_a,\n',
        '-99.0, 99.0,\n'),
    'invalid numbers accepted': ('if not np.all(np.isfinite(value)):',
        'if False:'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("tests",):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "foc_servo.py").write_text(text)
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
