from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="ion-cw-mutant-") as temp:
        mutant = Path(temp) / "project"
        shutil.copytree(ROOT / "ion", mutant / "ion")
        shutil.copytree(ROOT / "tests", mutant / "tests")
        model = mutant / "ion" / "model.py"
        source = model.read_text()
        original = "2 * secondary_peak - 2 * cfg.diode_drop_v"
        changed = "2 * secondary_peak - 4 * cfg.diode_drop_v"
        if source.count(original) != 1:
            raise SystemExit("could not isolate diode-drop target expression")
        model.write_text(source.replace(original, changed))
        env = os.environ.copy()
        env["PYTHONPATH"] = str(mutant)
        run = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "tests/test_model.py::test_default_converter_builds_near_one_kilovolt_with_small_sampled_ripple"],
            cwd=mutant,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(run.stdout, end="")
        if run.returncode == 0:
            raise SystemExit("FAIL: baseline acceptance test survived doubled diode drop")
        print("PASS: isolated doubled-diode-drop mutant was rejected by the baseline output criterion")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
