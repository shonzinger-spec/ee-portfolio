from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="sdr-dpd-mutant-") as temp:
        mutant = Path(temp) / "project"
        shutil.copytree(ROOT / "dpd", mutant / "dpd")
        shutil.copytree(ROOT / "tests", mutant / "tests")
        source_file = mutant / "dpd" / "linearizer.py"
        source = source_file.read_text()
        original = "out[start:] = design @ model.coefficients"
        changed = "out[start:] = np.asarray(signal, dtype=np.complex128)[start:]"
        if source.count(original) != 1:
            raise SystemExit("could not isolate the DPD application path")
        source_file.write_text(source.replace(original, changed))
        env = os.environ.copy()
        env["PYTHONPATH"] = str(mutant)
        run = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "tests/test_model.py::test_dpd_improves_held_out_aclr_and_evm_with_reported_papr_tradeoff"],
            cwd=mutant,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(run.stdout, end="")
        if run.returncode == 0:
            raise SystemExit("FAIL: held-out acceptance test survived a bypassed DPD")
        print("PASS: isolated DPD-bypass mutant was rejected by the held-out ACLR/EVM check")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
