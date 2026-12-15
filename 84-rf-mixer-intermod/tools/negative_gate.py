from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="rf-mixer-mutant-") as temp:
        mutant = Path(temp) / "project"
        shutil.copytree(ROOT / "rfmixer", mutant / "rfmixer")
        shutil.copytree(ROOT / "tests", mutant / "tests")
        model = mutant / "rfmixer" / "model.py"
        source = model.read_text()
        original = "cfg.lo_vpeak_v / 2"
        changed = "cfg.lo_vpeak_v / 4"
        if source.count(original) != 2:
            raise SystemExit("could not isolate both LO Fourier input coefficients")
        model.write_text(source.replace(original, changed))
        env = os.environ.copy()
        env["PYTHONPATH"] = str(mutant)
        run = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "tests/test_model.py::test_second_order_polynomial_produces_expected_difference_frequency"],
            cwd=mutant,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(run.stdout, end="")
        if run.returncode == 0:
            raise SystemExit("FAIL: second-order conversion test survived the LO amplitude mutant")
        print("PASS: isolated LO-amplitude mutant was rejected by the difference-frequency amplitude test")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
