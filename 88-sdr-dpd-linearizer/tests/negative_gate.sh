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
    'later rounds fitted to the original signal': ('dpd/pipeline.py', 'fit_indirect_learning(drive, capture',
        'fit_indirect_learning(train, capture'),
    'last round kept instead of the best': ('dpd/pipeline.py', '        if aclr < best_aclr:\n',
        '        if True:\n'),
    'correction used although it makes things worse': ('dpd/pipeline.py', '    return best, history',
        '    return best or model, history'),
    'measuring receiver has no noise': ('dpd/pipeline.py', 'return output + level * (noise[0] + 1j*noise[1])',
        'return output'),
    'correction not applied': ('dpd/linearizer.py', 'design @ model.coefficients, model.drive_limit',
        'padded[model.memory_depth - 1:], model.drive_limit'),
    'peaks not held at the limit': ('dpd/linearizer.py', 'return limit_envelope(design @ model.coefficients, model.drive_limit)',
        'return design @ model.coefficients'),
    'correction has no memory': ('dpd/linearizer.py', 'for delay in range(memory_depth):',
        'for delay in [0] * memory_depth:'),
    'correction uses the wrong powers': ('dpd/linearizer.py', 'np.abs(delayed) ** (order - 1)',
        'np.abs(delayed) ** order'),
    'correction gain wrong': ('dpd/linearizer.py', '    coefficients = scaled_coefficients / scales',
        '    coefficients = 1.05 * scaled_coefficients / scales'),
    'missing samples accepted': ('dpd/linearizer.py', 'if not np.all(np.isfinite(pa_input)) or not np.all(np.isfinite(pa_output)):',
        'if False:'),
    'amplifier never runs out of power': ('dpd/pa.py', 'return memory_polynomial(limit_envelope(signal, model.input_limit), model)',
        'return memory_polynomial(signal, model)'),
    'amplifier has no memory': ('dpd/pa.py', 'y += coefficient * delayed',
        'y += coefficient * nonlinear'),
    'limit changes the phase': ('dpd/pa.py', 'return x * np.minimum(1.0, limit / np.maximum(np.abs(x), 1e-300))',
        'return np.minimum(np.abs(x), limit).astype(complex)'),
    'amplifier never drifts': ('dpd/pa.py', 'return replace(model, coefficients=rows)',
        'return model'),
    'signal leaks by itself': ('dpd/signal.py', 'np.convolve(time_symbols.reshape(-1), channel_filter(cfg.fft_size), "same")',
        'time_symbols.reshape(-1)'),
    'block prefix from the wrong end': ('dpd/signal.py', 'time_symbols[:, -cfg.cyclic_prefix:]',
        'time_symbols[:, :cfg.cyclic_prefix]'),
    'data tones missing': ('dpd/signal.py', 'np.arange(1, ACTIVE_EACH_SIDE + 1)',
        'np.arange(1, ACTIVE_EACH_SIDE - 5)'),
    'better side reported as worst': ('dpd/metrics.py', 'max(lower_db, upper_db)',
        'min(lower_db, upper_db)'),
    'only part of the neighbouring channel counted': ('dpd/metrics.py', '(3*ACTIVE_EACH_SIDE + GUARD_BINS)',
        '(ACTIVE_EACH_SIDE + GUARD_BINS + 4)'),
    'signal error halved': ('dpd/metrics.py', 'evm = 100*math.sqrt',
        'evm = 50*math.sqrt'),
    'gain change counted as error': ('dpd/metrics.py', '    gain = np.vdot(ref[middle], x[middle]) / np.vdot(ref[middle], ref[middle]).real',
        '    gain = 1.0'),
    'peak level wrong': ('dpd/metrics.py', '10*math.log10(float(power.max()',
        '20*math.log10(float(power.max()'),
}
def run(change=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("dpd", "tests"):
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
