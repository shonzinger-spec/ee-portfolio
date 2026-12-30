from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
import cases  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("ngspice") is None, reason="ngspice not installed")
LIMIT_V = 6.5


@pytest.fixture(scope="module")
def results():
    return {name: cases.run_case(name) for name in cases.CASES}


@pytest.mark.parametrize("name,sign", [("as designed", 1), ("surge reversed", -1)])
def test_amplifier_stays_within_limit_for_both_polarities(results, name, sign):
    r = results[name]
    assert cases.peak(r, "amp") <= LIMIT_V
    assert sign * r["surge_10us"] > 0, "the surge must have the intended polarity"


@pytest.mark.parametrize("name", ["as designed", "surge reversed"])
def test_capacitor_delivers_its_360_joules(results, name):
    """Integrated from the simulated voltage and current, plus what is left at the end."""
    r = results[name]
    left = 0.5 * 45e-6 * r["end_store"] ** 2
    assert r["delivered_energy"] + left == pytest.approx(360.0, rel=1e-3)


@pytest.mark.parametrize("name", ["as designed", "surge reversed"])
def test_gap_fires_near_650_v_then_collapses(results, name):
    r = results[name]
    assert cases.peak(r, "surge") == pytest.approx(650, abs=5)
    # Hand calculation: 4000 V, 50 ohm source, 20 V arc plus 2 ohm.
    current = (4000 - 20) / 52
    assert abs(r["surge_10us"]) == pytest.approx(20 + 2 * current, rel=0.01)
    # The arc goes out at 0.5 A, leaving 21 V + 50 ohm x 0.5 A on the capacitor.
    assert abs(r["end_store"]) == pytest.approx(46, abs=1)


def test_gap_relieves_the_isolation_resistor(results):
    """The gap barely changes the amplifier voltage; it protects the resistor."""
    with_gap, without = results["as designed"], results["no spark gap"]
    assert cases.peak(without, "surge") > 3900
    assert with_gap["riso_energy"] < 0.01
    assert without["riso_energy"] > 3
    assert abs(cases.peak(without, "amp") - cases.peak(with_gap, "amp")) < 0.05


def test_either_clamp_stage_alone_is_enough_but_none_is_not(results):
    assert cases.peak(results["no first clamps"], "amp") <= LIMIT_V
    assert cases.peak(results["no second clamps"], "amp") <= LIMIT_V
    assert cases.peak(results["no clamps"], "amp") > 100


def test_each_clamp_stage_is_working(results):
    base = results["as designed"]
    assert cases.peak(results["no first clamps"], "clamp1") > cases.peak(base, "clamp1") + 1
    assert cases.peak(results["no second clamps"], "amp") > cases.peak(base, "amp") + 0.03


def test_both_polarities_are_protected_equally(results):
    for node in ("clamp1", "amp"):
        assert cases.peak(results["surge reversed"], node) == pytest.approx(
            cases.peak(results["as designed"], node), abs=0.005)


def test_run_script_writes_both_waveforms():
    done = subprocess.run(["sh", str(ROOT / "sim/run_spice.sh")], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stdout + done.stderr
    assert float(re.search(r"^max_amp\s*=\s*(\S+)", done.stdout, re.M).group(1)) <= LIMIT_V
    for name in ("protection_first_1us.csv", "protection_waveform.csv"):
        assert (ROOT / "results" / name).stat().st_size > 1000
