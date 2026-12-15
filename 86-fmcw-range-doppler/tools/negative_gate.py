from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="fmcw-mutant-") as temp:
        mutant = Path(temp) / "project"
        shutil.copytree(ROOT / "fmcw", mutant / "fmcw")
        shutil.copytree(ROOT / "tests", mutant / "tests")
        source_file = mutant / "fmcw" / "model.py"
        source = source_file.read_text()
        original = '"closing_velocity_m_s": velocity_bins[d],'
        changed = '"closing_velocity_m_s": -velocity_bins[d],'
        if source.count(original) != 1:
            raise SystemExit("could not isolate closing-velocity axis mapping")
        source_file.write_text(source.replace(original, changed))
        env = os.environ.copy()
        env["PYTHONPATH"] = str(mutant)
        run = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "tests/test_model.py::test_default_processing_detects_both_targets_in_range_and_velocity"],
            cwd=mutant,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(run.stdout, end="")
        if run.returncode == 0:
            raise SystemExit("FAIL: detection test survived the reversed velocity-axis mutant")
        print("PASS: isolated reversed-velocity-axis mutant was rejected by the two-target test")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
