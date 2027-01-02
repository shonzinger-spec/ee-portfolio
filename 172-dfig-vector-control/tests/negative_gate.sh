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
    'simple Euler steps': ('dfig/model.py', 'u + h / 6 * (p + 2 * q + 2 * r + s)',
        'u + h * p'),
    'stator flux turns too slowly': ('dfig/model.py', 'c.rs_ohm * i_s - 1j * w * psi_s',
        'c.rs_ohm * i_s - .99j * w * psi_s'),
    'rotor slip ignored': ('dfig/model.py', '1j * (w - c.pole_pairs * speed) * psi_r,',
        '1j * w * psi_r,'),
    'rotor resistance wrong': ('dfig/model.py', 'v_r - c.rr_ohm * i_r',
        'v_r - 2 * c.rr_ohm * i_r'),
    'torque halved': ('dfig/model.py', 'return 1.5 * c.pole_pairs * (psi_s',
        'return .75 * c.pole_pairs * (psi_s'),
    'inertia wrong': ('dfig/model.py', '/ c.inertia_kg_m2)',
        '/ (2 * c.inertia_kg_m2))'),
    'rotor power left out': ('dfig/model.py', 'rows.append((s.wind_m_s, p_ref, stator.real + rotor,',
        'rows.append((s.wind_m_s, p_ref, stator.real,'),
    'line voltage taken as phase peak': ('dfig/model.py', 'self.grid_line_voltage_v * math.sqrt(2 / 3)',
        'self.grid_line_voltage_v / math.sqrt(3)'),
    'reactive power with the wrong sign': ('dfig/model.py', '(q_ref + self.trim_q) / per_amp',
        '-(q_ref + self.trim_q) / per_amp'),
    'slow correction of active power missing': ('dfig/model.py', 'self.trim_p += c.power_integral_per_s',
        'self.trim_p += 0'),
    'slow correction of reactive power missing': ('dfig/model.py', 'self.trim_q += c.power_integral_per_s',
        'self.trim_q += 0'),
    'integrals run on at a limit': ('dfig/model.py', 'if v == v_wanted:',
        'if True:'),
    'power correction runs on at the current limit': ('dfig/model.py', 'if target == wanted:',
        'if True:'),
    'current limit ignored': ('dfig/model.py', 'target = limited(wanted, c.rotor_current_limit_a)',
        'target = wanted'),
    'voltage limit ignored': ('dfig/model.py', 'v = limited(v_wanted, c.rotor_voltage_limit_v)',
        'v = v_wanted'),
    'slip voltage not prepared': ('dfig/model.py', '+ self.integral + 1j * slip * psi_r * turn',
        '+ self.integral'),
    'current loop twice as fast as stated': ('dfig/model.py', 'v_wanted = c.leakage_h *',
        'v_wanted = 2 * c.leakage_h *'),
    'wind power with the square of the wind': ('dfig/model.py', 'power_coefficient(ratio) * wind_m_s**3)',
        'power_coefficient(ratio) * 10 * wind_m_s**2)'),
    'wrong best speed': ('dfig/model.py', '((116 / 12.5 + 5) / 116 + 0.035)',
        '((116 / 12.5 + 5) / 116 + 0.03)'),
    'power cap ignored': ('dfig/model.py', 'min(s.power_cap_w, c.rated_power_w)',
        'c.rated_power_w'),
    'copper loss of the rotor forgotten': ('dfig/model.py', 'c.rs_ohm * abs(i_s) ** 2 + c.rr_ohm * abs(i_r) ** 2),',
        'c.rs_ohm * abs(i_s) ** 2),'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("dfig", "tests", "examples"):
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
