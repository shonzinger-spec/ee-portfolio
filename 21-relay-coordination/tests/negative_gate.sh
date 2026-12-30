#!/bin/sh
# Break one curve constant or rule at a time and require a test to fail.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
exec "${PYTHON:-python3}" - "$root" <<'PY'
from pathlib import Path
import shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "relay_coord/coordination.py").read_text()
mutants = {
    "margin not required": ("backup_times - primary_times[p_index] >= minimum_margin_s - 1e-9", "backup_times - primary_times[p_index] >= -1e-9"),
    "moderately inverse constant": ("0.1140", "0.2140"),
    "very inverse constant": ("19.61", "16.91"),
    "extremely inverse constant": ("28.2", "38.2"),
    "time dial ignored": ("return settings.tds * (", "return ("),
    "slowest backup chosen": ("np.argmin(backup_times", "np.argmax(backup_times"),
    "first backup chosen": ("feasible_backup[np.argmin(backup_times[feasible_backup].mean(axis=1))]", "feasible_backup[0]"),
    "slowest primary chosen": ("if objective < best_objective:", "if best is None or objective > best_objective:"),
    "load margin ignored": ("* self.ct_secondary_a * self.pickup_margin_factor", "* self.ct_secondary_a"),
    "sensitivity not required": ("if psm_minimum < minimum_multiple:", "if psm_minimum <= 1.0:"),
    "matrix ignores margin": ("and margin + 1e-9 >= minimum_margin_s", "and True"),
}
with tempfile.TemporaryDirectory() as tmp:
    for folder in ("relay_coord", "tests"):
        shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
    def run(text):
        (Path(tmp) / "relay_coord/coordination.py").write_text(text)
        return subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests"],
                              cwd=tmp, capture_output=True, text=True)
    if run(source).returncode:
        sys.exit("FAIL: tests fail before any mutation")
    for name, (old, new) in mutants.items():
        assert source.count(old) == 1, name
        result = run(source.replace(old, new))
        if result.returncode != 1:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}")
        print("CAUGHT", name)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
