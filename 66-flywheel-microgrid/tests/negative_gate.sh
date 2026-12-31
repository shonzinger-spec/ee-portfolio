#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "microgrid/model.py").read_text()
mutants = {
    'phase error read one step late': ('                error_deg = math.degrees(g.phase_error_rad)',
        '                error_deg = math.degrees(wrap_phase(g.phase_error_rad - 2 * math.pi * cfg.nominal_hz * dt_s))'),
    'trim turns the wrong way': ('trim = clamp(-error_deg',
        'trim = clamp(error_deg'),
    'phase not checked before closing': ('abs(error_deg) <= cfg.sync_phase_limit_deg and ',
        ''),
    'frequency not checked before closing': (' and abs(g.trim_hz) <= cfg.sync_frequency_limit_hz:',
        ':'),
    'closes during run-up': ('cfg.crank_duration_s + cfg.runup_duration_s - 1e-9',
        'cfg.crank_duration_s - 1e-9'),
    'no protection trip': ('if abs(bus_hz - cfg.nominal_hz) >= cfg.bus_trip_hz:',
        'if False:'),
    'flywheel power after its energy is gone': ('        fw_power = min(fw_power, (energy - cfg.minimum_energy_j) * eta / dt_s / 1e6)\n',
        ''),
    'converter loss ignored': ('(fw_power / eta if fw_power > 0',
        '(fw_power if fw_power > 0'),
    'recharging is lossless': ('else fw_power * eta)',
        'else fw_power)'),
    'never recharges': ('target = clamp(target, -recharge,',
        'target = clamp(target, 0.0,'),
    'engine overloaded': ('clamp(wanted, 0.0, cfg.generator_rating_mw * pickup)',
        'clamp(wanted, 0.0, 2 * cfg.generator_rating_mw * pickup)'),
    'converter limit ignored': ('target = clamp(target, -recharge, cfg.flywheel_max_power_mw)',
        'target = clamp(target, -recharge, 99.0)'),
    'no frequency support': ('+ cfg.flywheel_frequency_gain_mw_hz * (cfg.nominal_hz - bus_hz)',
        ''),
    'inertia halved': ('cfg.nominal_hz / (2 * cfg',
        'cfg.nominal_hz / (cfg'),
    'load damping ignored': (' - cfg.load_damping_mw_hz * deviation',
        ''),
    'power rises faster than its limit': ('(1 - math.exp(-dt_s / cfg.converter_tau_s)), -slew, slew)',
        '(1 - math.exp(-dt_s / cfg.converter_tau_s)), -9.0, 9.0)'),
    'rotor energy doubled': ('return 0.5 * self.flywheel_inertia_kgm2 * omega**2\n\n    @property\n    def minimum',
        'return self.flywheel_inertia_kgm2 * omega**2\n\n    @property\n    def minimum'),
    'invalid numbers accepted': ('if not all(math.isfinite(v) for v in (*numbers',
        'if False and not all(math.isfinite(v) for v in (*numbers'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("microgrid", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "microgrid/model.py").write_text(text)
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
