from pathlib import Path
import re
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
NGSPICE = shutil.which("ngspice")


@pytest.mark.skipif(NGSPICE is None, reason="ngspice not installed")
def test_transient_protects_amp_node_in_idealized_deck(tmp_path):
    result_dir = ROOT / "results"
    result_dir.mkdir(exist_ok=True)
    result = subprocess.run([str(ROOT / "sim/run_spice.sh")], cwd=ROOT, capture_output=True, text=True, timeout=30)
    log = (result_dir / "ngspice.log").read_text()
    assert result.returncode == 0, result.stdout + result.stderr + log
    assert "Error:" not in log and "aborted" not in log
    maximum = re.search(r"max_amp\s*=\s*([-+0-9.eE]+)", log)
    minimum = re.search(r"min_amp\s*=\s*([-+0-9.eE]+)", log)
    energy = 0.5 * 45e-6 * 4000**2
    assert energy == pytest.approx(360.0)
    assert maximum and minimum
    assert float(maximum.group(1)) <= 6.5
    assert float(minimum.group(1)) >= -6.5
    assert (result_dir / "protection_waveform.csv").exists()
