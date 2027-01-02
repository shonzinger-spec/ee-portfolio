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
    'spikes judged at mean current': ('optimizer.py', 'peak_v, limit = v + peak * r.peak_ohm,',
        'peak_v, limit = v + 2 / math.pi * peak * r.peak_ohm,'),
    'every transistor charged with a full loss': ('optimizer.py', 'half_bridges * inv.switching_frequency_hz * (on + off)',
        '2 * half_bridges * inv.switching_frequency_hz * (on + off)'),
    'voltage rise left out of the loss': ('optimizer.py', 'np.maximum(0, v * i * e.voltage_rise_s / 2 - stored) + ',
        ''),
    'speed of the voltage rise left out': ('optimizer.py', 'max(slopes.values()),\n',
        'r.slope_ohm_per_s * peak / 1e9,\n'),
    'recovery charge forgotten': ('optimizer.py', 'v * d.recovery_charge_c * i / d.recovery_reference_current_a',
        '0'),
    'capacitor charge forgotten at turn-on': ('optimizer.py', 'i / d.recovery_reference_current_a + stored',
        'i / d.recovery_reference_current_a'),
    'loop inductance ignored at turn-on': ('optimizer.py', '(v - drop) * i',
        'v * i'),
    'internal gate resistance forgotten': ('optimizer.py', 'd.driver_resistance_ohm + d.internal_gate_resistance_ohm',
        'd.driver_resistance_ohm'),
    'whole source charge used': ('optimizer.py', 'd.gate_source_charge_c * (1 - d.gate_threshold_v / d.gate_plateau_v)',
        'd.gate_source_charge_c'),
    'turn-off driven to zero volts': ('optimizer.py', '/ (d.gate_plateau_v - d.gate_off_v),',
        '/ d.gate_plateau_v,'),
    'no damping': ('optimizer.py', '[-r / inductance, -1',
        '[0, -1'),
    'output capacitance halved': ('optimizer.py', '[1 / capacitance, 0, -1 / capacitance, 0]',
        '[2 / capacitance, 0, -2 / capacitance, 0]'),
    'transistor current falls too slowly': ('optimizer.py', '1.0, -1 / fall_s]',
        '1.0, -.5 / fall_s]'),
    'capacitances charged instantly': ('optimizer.py', 'max(e.voltage_rise_s, 2 * d.coss_effective_f * v / peak)',
        'e.voltage_rise_s'),
    'lanes ignored in conduction': ('optimizer.py', '* d.rds_on_ohm / inv.parallel_lanes',
        '* d.rds_on_ohm'),
    'gate loss for half of the transistors': ('optimizer.py', 'gate = 2 * half_bridges',
        'gate = half_bridges'),
    'voltage limit ignored': ('optimizer.py', 'peak_v <= limit * (1 + 1e-9) and ',
        ''),
    'speed limit ignored': ('optimizer.py', ' and max(slopes.values()) <= inv.max_dvdt_v_per_ns * (1 + 1e-9)',
        ''),
    'best value only from the sweep': ('optimizer.py', 'return evaluate(brentq(excess, rows[k - 1]["gate_resistance_ohm"], rows[k]["gate_resistance_ohm"], xtol=1e-9), d, layout, inv)',
        'return rows[k]'),
    'losses at the peak instead of over the wave': ('optimizer.py', 'np.sin((np.arange(angles) + .5) * math.pi / angles)',
        'np.ones(angles)'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("tests", "examples"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(root / "optimizer.py", tmp)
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
