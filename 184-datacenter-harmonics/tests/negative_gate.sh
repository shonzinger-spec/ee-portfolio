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
    'spectrum half too small': ('harmonics.py', '* math.sqrt(2) / wave.shape[-1]',
        '* math.sqrt(.5) / wave.shape[-1]'),
    'power factor ignored': ('harmonics.py', 's.voltage_ll_v * s.power_factor)',
        's.voltage_ll_v)'),
    'current ahead instead of behind': ('harmonics.py', '- math.acos(s.power_factor) +',
        '+ math.acos(s.power_factor) +'),
    'time shift not multiplied by the order': ('harmonics.py', 'share * np.sin(order * angle) for',
        'share * np.sin(order * (angle - shift[:, :, None]) + shift[:, :, None]) for'),
    'no timing differences': ('harmonics.py', 'rng.normal(0, s.timing_spread_rad,',
        'rng.normal(0, 0 * s.timing_spread_rad,'),
    'reactance the same for all orders': ('harmonics.py', '1j * ORDERS * rx[1]',
        '1j * rx[1]'),
    'resistance grows too fast': ('harmonics.py', 'rx[0] * np.sqrt(ORDERS)',
        'rx[0] * ORDERS'),
    'supply strength used only for the limit': ('harmonics.py', 'size = s.voltage_ll_v**2 / (s.short_circuit_mva * 1e6)',
        'size = s.voltage_ll_v**2 / 20e6'),
    'short-circuit current wrong': ('harmonics.py', 's.short_circuit_mva * 1e6 / (math.sqrt(3) * s.voltage_ll_v)',
        's.short_circuit_mva * 1e6 / s.voltage_ll_v'),
    'capacitor wrong by root three': ('harmonics.py', 's.capacitor_kvar * 1000 / s.voltage_ll_v**2\n',
        's.capacitor_kvar * 3000 / s.voltage_ll_v**2\n'),
    'capacitor does not react to frequency': ('harmonics.py', 'capacitor = 1j * ORDERS[1:] *',
        'capacitor = 1j *'),
    'load current raises the voltage': ('harmonics.py', 'source[:, 1:] / z - load_i[:, 1:]',
        'source[:, 1:] / z + load_i[:, 1:]'),
    "supply current without the capacitor's part": ('harmonics.py', 'grid[:, 1:] = (source[:, 1:] - pcc[:, 1:]) / z',
        'grid[:, 1:] = load_i[:, 1:]'),
    'zone carries all racks': ('harmonics.py', 'racks[:, zone == k].sum(axis=1)',
        'racks.sum(axis=1)'),
    'rack cable forgotten': ('harmonics.py', ' - racks[:, k] * impedance(s.rack_cable_ohm)',
        ''),
    'limit for the sum of currents ignored': ('harmonics.py', ' and together(i_pct).max() <= total',
        ''),
    'limit for single currents ignored': ('harmonics.py', 'np.all(worst_i <= each[2:]) and ',
        ''),
    'limit for single voltages ignored': ('harmonics.py', 'worst_v.max() <= VOLTAGE_LIMIT_EACH_PCT and ',
        ''),
    'limit for the sum of voltages ignored': ('harmonics.py', ' and together(v_pct["connection point"]).max() <= VOLTAGE_LIMIT_TOTAL_PCT',
        ''),
    'even orders not halved': ('harmonics.py', '(.5 if h in (2, 4, 6) else 1)',
        '1'),
    'limit row off by one at the border': ('harmonics.py', 'if ratio < row[0])',
        'if ratio <= row[0])'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("tests", "examples"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(root / "harmonics.py", tmp)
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
