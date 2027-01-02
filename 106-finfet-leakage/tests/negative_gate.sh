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
    'channel length does not weaken the barrier': ('finfet_leakage/model.py', 'return x * 1e-9, top - pull',
        'return x * 1e-9, top - pull * 0 * (x != x)'),
    'drain does not pull the barrier down': ('finfet_leakage/model.py', 'at_drain = at_source + device.vdd_v',
        'at_drain = at_source'),
    'gate cannot lower the barrier': ('finfet_leakage/model.py', 'top = device.barrier_ev - device.gate_voltage_v',
        'top = device.barrier_ev'),
    'fin thickness ignored': ('finfet_leakage/model.py', '(1 + ratio * t / (4 * d))',
        '1.0'),
    'tunneling path counted once': ('finfet_leakage/model.py', 'np.exp(-2.0 * math.sqrt',
        'np.exp(-1.0 * math.sqrt'),
    'barrier above the electron not respected': ('finfet_leakage/model.py', 'np.maximum(barrier_ev[None, :] - energy[:, None], 0.0)',
        'np.maximum(barrier_ev[None, :] + 0 * energy[:, None], 0.0)'),
    'tunneling happens at full strength': ('finfet_leakage/model.py', 'wkb_transmission(barrier, x, below, device.transport_mass_ratio))',
        '1.0)'),
    'nothing flows back from the drain': ('finfet_leakage/model.py', '               - _modes(energy + device.vdd_v, device.temperature_k, device.transport_mass_ratio))',
        '               )'),
    'temperature ignored': ('finfet_leakage/model.py', 'thermal = KB * temperature_k',
        'thermal = KB * 300.0'),
    'both electron spins counted twice': ('finfet_leakage/model.py', 'scale = 2 * device.valley_count',
        'scale = 4 * device.valley_count'),
    'one valley only': ('finfet_leakage/model.py', 'scale = 2 * device.valley_count',
        'scale = 2'),
    'gate wraps one side only': ('finfet_leakage/model.py', '(2 * self.fin_height_nm + self.fin_thickness_nm)',
        '(self.fin_height_nm + self.fin_thickness_nm)'),
    'gate current grows with the channel': ('finfet_leakage/model.py', 'device.width_um * device.gate_overlap_nm * 1e-3',
        'device.width_um * device.channel_length_nm * 1e-3'),
    'insulation thickness ignored': ('finfet_leakage/model.py', 'chance(device.gate_oxide_thickness_nm, across)',
        'chance(device.gate_reference_thickness_nm, across)'),
    'gate current ignores the voltage': ('finfet_leakage/model.py', 'across = device.vdd_v - device.gate_voltage_v',
        'across = device.gate_reference_voltage_v'),
    'one path left out of the total': ('finfet_leakage/model.py', 'total = sum(parts.values())',
        "total = sum(parts.values()) - parts['gate_direct_tunneling_a'] * 0.5"),
    'smallest path named as the largest': ('finfet_leakage/model.py', 'PATHS[max(parts, key=parts.get)]',
        'PATHS[min(parts, key=parts.get)]'),
    'swing in the wrong logarithm': ('finfet_leakage/model.py', '/ math.log10(high / low)',
        '/ math.log(high / low)'),
    'switched-on transistor accepted': ('finfet_leakage/model.py', 'if not 0 <= self.gate_voltage_v < self.barrier_ev:',
        'if not 0 <= self.gate_voltage_v:'),
    'missing setting accepted': ('finfet_leakage/model.py', 'if not math.isfinite(getattr(self, item.name)):',
        'if False:'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("finfet_leakage", "tests"):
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
