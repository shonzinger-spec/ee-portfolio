from pathlib import Path
import re
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
NGSPICE = shutil.which("ngspice")


def run_deck(name):
    deck = ROOT / "tests" / "decks" / name
    result = subprocess.run([NGSPICE, "-b", str(deck)], cwd=deck.parent,
                            capture_output=True, text=True, timeout=30, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout + result.stderr


@pytest.mark.skipif(NGSPICE is None, reason="ngspice executable is not installed")
def test_macro_model_runs_ac_and_noise_analysis():
    output = run_deck("ac_noise.cir")
    gain = re.search(r"gain_1hz\s*=\s*([-+0-9.eE]+)", output)
    gain_10mhz = re.search(r"gain_10mhz\s*=\s*([-+0-9.eE]+)", output)
    assert gain and gain_10mhz, output
    assert float(gain.group(1)) > 0.0
    assert float(gain_10mhz.group(1)) < 0.5
    assert "onoise_total" in output.lower()


@pytest.mark.skipif(NGSPICE is None, reason="ngspice executable is not installed")
def test_output_swing_stays_inside_rail_headroom():
    output = run_deck("swing.cir")
    maximum = re.search(r"max_out\s*=\s*([-+0-9.eE]+)", output)
    minimum = re.search(r"min_out\s*=\s*([-+0-9.eE]+)", output)
    assert maximum and minimum, output
    assert float(maximum.group(1)) <= 13.6
    assert float(minimum.group(1)) >= -13.6


@pytest.mark.skipif(NGSPICE is None, reason="ngspice executable is not installed")
def test_output_current_limit_is_enforced():
    output = run_deck("current_limit.cir")
    maximum_current = re.search(r"max_load_current\s*=\s*([-+0-9.eE]+)", output)
    assert maximum_current, output
    assert float(maximum_current.group(1)) <= 0.0251
    assert float(maximum_current.group(1)) > 0.015


def test_model_exposes_required_nonideal_parameters_and_noise_source():
    model = (ROOT / "opamp_model" / "generic_opamp.sub").read_text()
    for token in ("A0=", "FP1=", "FP2=", "FCMRR=", "CMRR=", "VOS=",
                  "IBIAS=", "EN=", "RNOISEP", "RNOISEN", "BOUT", "IMAX="):
        assert token in model
    assert model.lower().count(".subckt") == 1
    assert model.lower().count(".ends") == 1
