from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="beamforming-mutant-") as temp:
        mutant = Path(temp) / "project"
        shutil.copytree(ROOT / "arraybeam", mutant / "arraybeam")
        shutil.copytree(ROOT / "tests", mutant / "tests")
        model = mutant / "arraybeam" / "model.py"
        source = model.read_text()
        original = "phase_deg = -360.0 * (position_m / wavelength) * scan_sine"
        changed = "phase_deg = +360.0 * (position_m / wavelength) * scan_sine"
        if source.count(original) != 1:
            raise SystemExit("could not isolate steering phase-sign expression")
        model.write_text(source.replace(original, changed))
        env = os.environ.copy()
        env["PYTHONPATH"] = str(mutant)
        run = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "tests/test_model.py::test_default_64_element_array_steers_to_45_degrees"],
            cwd=mutant,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(run.stdout, end="")
        if run.returncode == 0:
            raise SystemExit("FAIL: the steering test survived a reversed phase progression")
        print("PASS: isolated reversed-phase mutant was rejected by the 45-degree steering test")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
