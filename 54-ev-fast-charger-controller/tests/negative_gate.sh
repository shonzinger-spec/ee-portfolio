#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "evcharger/model.py").read_text()
mutants = {
    '55 C cutoff removed': ('    if level == 3:\n        return 0.0, "THERMAL_CUTOFF"',
        '    if level == 3:\n        return profile_current_a, "THERMAL_LEVEL_2"'),
    'cutoff not latched': ('                thermal_latched_off = True',
        '                thermal_latched_off = False'),
    'hot levels do not reduce current': ('desired = min(profile_a, thermal_a, cv_a,',
        'desired = min(profile_a, cv_a,'),
    'no thermal hysteresis': ('THERMAL_HYSTERESIS_C = 2.0',
        'THERMAL_HYSTERESIS_C = 0.0'),
    'failed temperature reading accepted': ('                and PLAUSIBLE_TEMP_C[0] <= frame.core_temp_c <= PLAUSIBLE_TEMP_C[1]\n',
        '                and not frame.core_temp_c < PLAUSIBLE_TEMP_C[0]\n'),
    'implausible cell voltage accepted': ('                and PLAUSIBLE_CELL_V[0] <= frame.max_cell_terminal_v <= PLAUSIBLE_CELL_V[1]\n',
        ''),
    'implausible pack voltage accepted': ('                and PLAUSIBLE_PACK_V[0] <= frame.pack_terminal_v <= PLAUSIBLE_PACK_V[1])',
        ')'),
    'charges below freezing': ('    if core_temp_c < 0.0:',
        '    if False:'),
    'no cold limit': ('        return profile_current_a * 0.30, "COLD_LIMIT"',
        '        return profile_current_a, "COLD_LIMIT"'),
    'checksum ignored': ('zlib.crc32(payload) != frame.crc32 or ',
        ''),
    'old frame accepted': ('0 <= age <= timeout_s and',
        '0 <= age and'),
    'future frame accepted': ('0 <= age <= timeout_s and',
        'age <= timeout_s and'),
    'no cell voltage taper': ('cv_a = profile_a * min(1.0, remaining / max(taper_span, 1e-9))',
        'cv_a = profile_a'),
    'no station voltage limit': ('max(0.0, voltage_headroom_a), max(0.0, station_a))',
        'max(0.0, voltage_headroom_a))'),
    'no power limit': ('profile_a = min(c.cc_c_rate * p.capacity_ah, c.max_current_a, power_a)',
        'profile_a = min(c.cc_c_rate * p.capacity_ah, c.max_current_a)'),
    'power limit ignores the voltage rise': ('            power_a = 2 * 0.999 *',
        '            source_v += current[k] * p.pack_resistance_ohm; p_r = 0\n            power_a = 1.02 * 2 *'),
    'no current limit': ('profile_a = min(c.cc_c_rate * p.capacity_ah, c.max_current_a, power_a)',
        'profile_a = min(c.cc_c_rate * p.capacity_ah, power_a)'),
    'no slew limit on falling current': ('                          -c.current_slew_a_per_s * dt_s, c',
        '                          -1e9, c'),
    'no slew limit on rising current': (', c.current_slew_a_per_s * dt_s)',
        ', 1e9)'),
    'stop is not immediate': ('0.0 if stop else max',
        'max'),
    'full pack keeps charging': ('elif frame.soc >= 1.0:',
        'elif False:'),
    'polarization heat omitted': ('                  + current[k + 1] * polarization * p.cells_in_series)',
        '                  )'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("evcharger", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "evcharger/model.py").write_text(text)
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
