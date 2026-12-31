#!/usr/bin/env bash
# Break one rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "flyback_optimizer/design.py").read_text()
mutants = {
    'power not checked against the current limit': ('if point.peak_a > spec.current_limit_a:',
        'if False:'),
    'low-power mode missing': ('if middle >= full_ripple / 2:',
        'if True:'),
    'losses not added to the input power': ('operating_point(spec, spec.output_power_w + loss)',
        'operating_point(spec, spec.output_power_w)'),
    'core loss uses the peak flux': ('* point.ripple_a / (turns * ae) / 2',
        '* point.peak_a / (turns * ae)'),
    'core loss uses the full swing': ('* point.ripple_a / (turns * ae) / 2',
        '* point.ripple_a / (turns * ae)'),
    'secondary loss left out': ('for fraction in (point.duty, point.second_interval):',
        'for fraction in (point.duty,):'),
    'steady current charged with AC resistance': ('(mean**2 + ac_factor * (rms**2 - mean**2))',
        'ac_factor * rms**2'),
    'one layer assumed': ('layers = math.ceil(turns / per_layer)',
        'layers = 1'),
    'layer effect missing': ('2 * (layers**2 - 1) / 3',
        '0 * (layers**2 - 1) / 3'),
    'wire spacing ignored': (' * math.sqrt(wire_diameter_m / pitch_m)',
        ''),
    'secondary takes no window space': ('fill = 2 * turns * copper_area / aw',
        'fill = turns * copper_area / aw'),
    'field spreading ignored': ('side = math.sqrt(area_m2)\n',
        'return needed * area_m2\n'),
    'core path left out of the gap': (' - path_m / (permeability * area_m2)',
        ''),
    'gap limit ignored': (' or gap > _number(core, "max_gap_mm") * 1e-3',
        ''),
    'saturation limit ignored': ('if limit_flux >= min(spec.max_flux_density_t, _number(material, "Bsat_T")):',
        'if False:'),
    "core's own saturation ignored": ('min(spec.max_flux_density_t, _number(material, "Bsat_T"))',
        'spec.max_flux_density_t'),
    'temperature limit ignored': ('if spec.ambient_c + rise > spec.max_temperature_c:',
        'if False:'),
    'window height ignored': (' or 2 * layers * pitch * width > aw',
        ''),
    'layer limit ignored': (' or layers > int(core["max_layers"])',
        ''),
    'cold copper resistance': ('(1 + COPPER_TEMP_COEFF * (temperature_c - 20))',
        '1'),
    'designs not ranked': ('results.sort(key=lambda item: item["total_loss_w"])',
        'pass'),
    'missing setting accepted': ('if not math.isfinite(value) or value <= 0:\n                raise',
        'if False:\n                raise'),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("flyback_optimizer", "data", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / "flyback_optimizer/design.py").write_text(text)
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
