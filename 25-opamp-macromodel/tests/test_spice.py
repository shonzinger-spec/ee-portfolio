from pathlib import Path
import math
import re
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "opamp_model" / "generic_opamp.sub"
NGSPICE = shutil.which("ngspice")
pytestmark = pytest.mark.skipif(NGSPICE is None, reason="ngspice executable is not installed")


def spice(deck, cwd):
    """Run a deck and return every "name = value" it prints."""
    result = subprocess.run([NGSPICE, "-b", str(deck)], cwd=cwd, capture_output=True, text=True, timeout=60, check=False)
    text = result.stdout + result.stderr
    assert result.returncode == 0 and "rror" not in text and "failed" not in text, text
    return {k.lower(): float(v) for k, v in re.findall(r"^(\S+)\s*=\s*([-+0-9.eE]+)", text, re.M)}


@pytest.fixture
def bench(tmp_path):
    def run(circuit, control, parameters="", load="10k", supply=15):
        deck = tmp_path / "deck.cir"
        deck.write_text("\n".join(["* bench", f".include {MODEL}", f"VCC VP 0 {supply}", f"VEE VN 0 -{supply}",
                                   circuit.replace("OPAMP", f"GENERIC_OPAMP {parameters}"),
                                   f"RL OUT 0 {load}", ".control", "set noaskquit", control, ".endc", ".end", ""]))
        return spice(deck, tmp_path)
    return run


FOLLOWER = "XU IN OUT VP VN OUT OPAMP\n"
OPEN = "VIN IN 0 DC -50u AC 1\nXU IN 0 VP VN OUT OPAMP\n"


def test_open_loop_gain_and_both_poles(bench):
    r = bench(OPEN, "ac dec 100 1 10Meg\nmeas ac low FIND vm(out) AT=1\nmeas ac mid FIND vm(out) AT=10k\n"
              "meas ac high FIND vm(out) AT=2Meg\nmeas ac phase FIND vp(out) AT=1Meg")
    divider = 10_000 / 10_050
    gain = lambda f: 1e5 * divider / math.hypot(1, f / 10) / math.hypot(1, f / 1e6)
    assert (r["low"], r["mid"], r["high"]) == pytest.approx((gain(1), gain(1e4), gain(2e6)), rel=.002)
    assert r["phase"] == pytest.approx(-math.pi / 2 - math.pi / 4, abs=.01)


def test_common_mode_error_rises_with_frequency(bench):
    # Reported against the input: divide the output by the gain at the same frequency.
    r = bench("VC C 0 DC 0 AC 1\nXU C C VP VN OUT OPAMP\n", "ac dec 100 1 1Meg\nmeas ac a FIND vm(out) AT=1\n"
              "meas ac b FIND vm(out) AT=1k\nmeas ac c FIND vm(out) AT=100k", "VOS=0")
    gain = lambda f: 1e5 * 10_000 / 10_050 / math.hypot(1, f / 10) / math.hypot(1, f / 1e6)
    rejection = [gain(f) / r[k] for f, k in ((1, "a"), (1e3, "b"), (1e5, "c"))]
    assert rejection == pytest.approx([1e5, 1e5 / math.sqrt(2), 1e3], rel=.02)


def test_offset_and_bias_current(bench):
    r = bench("VIN IN 0 DC 0\n" + FOLLOWER, "op\nprint v(out)")
    assert r["v(out)"] == pytest.approx(50e-6, rel=.001)
    # 10 pA through 100 Mohm drops 1 mV below ground.
    r = bench("VIN S 0 DC 0\nRS S IN 100Meg\n" + FOLLOWER, "op\nprint v(out)", "VOS=0")
    assert r["v(out)"] == pytest.approx(-1e-3, rel=.01)
    # The same current into the other input lifts the output through the feedback resistor.
    r = bench("VIN IN 0 DC 0\nRF OUT A 100Meg\nXU IN A VP VN OUT OPAMP\n", "op\nprint v(out)", "VOS=0")
    assert r["v(out)"] == pytest.approx(1e-3, rel=.01)


@pytest.mark.parametrize("density", [5e-9, 20e-9])
def test_noise_is_the_stated_density_and_nothing_more(bench, density):
    r = bench("VIN IN 0 DC 0 AC 1\n" + FOLLOWER, "noise v(out) VIN dec 100 1k 100k\nprint onoise_total", f"EN={density}")
    assert r["onoise_total"] == pytest.approx(density * math.sqrt(99e3), rel=.01)


def test_swing_reaches_the_headroom_on_both_sides(bench):
    for volts in (20, -20):
        r = bench(f"VIN IN 0 DC {volts}\n" + FOLLOWER, "op\nprint v(out)")
        assert r["v(out)"] == pytest.approx(math.copysign(13.5 * 10_000 / 10_050, volts), rel=1e-3)
    assert bench("VIN IN 0 DC 20\n" + FOLLOWER, "op\nprint v(out)", supply=5)["v(out)"] == pytest.approx(3.5, rel=.01)


def test_current_limit_both_ways_and_where_it_comes_from(bench):
    for volts, supply, other in ((10, "i(vcc)", "i(vee)"), (-10, "i(vee)", "i(vcc)")):
        r = bench(f"VIN IN 0 DC {volts}\n" + FOLLOWER, "op\nprint v(out) i(VCC) i(VEE)", load="10")
        assert r["v(out)"] == pytest.approx(math.copysign(.25, volts), rel=1e-3)
        assert abs(r[supply]) == pytest.approx(26e-3, rel=1e-3) and abs(r[other]) == pytest.approx(1e-3, rel=1e-3)


def test_output_resistance_without_feedback(bench):
    values = [bench("VIN IN 0 DC 0\nXU IN 0 VP VN OUT OPAMP\n", "op\nprint v(out)", "VOS=10u", load=load)["v(out)"]
              for load in ("1Meg", "1k")]
    assert values[0] / values[1] - 1 == pytest.approx(.05, abs=.001)


def test_slew_rate_both_ways(bench):
    for low, high, rate in ((0, 10, 1e6), (10, 0, 1e6), (0, 10, 5e5)):
        edge = "RISE" if high > low else "FALL"
        first, second = (2, 8) if high > low else (8, 2)
        r = bench(f"VIN IN 0 PULSE({low} {high} 1u 1n 1n 90u 200u)\n" + FOLLOWER,
                  f"tran 20n 60u\nmeas tran a WHEN v(out)={first} {edge}=1\nmeas tran b WHEN v(out)={second} {edge}=1", f"SR={rate}")
        assert 6 / (r["b"] - r["a"]) == pytest.approx(rate, rel=.02)


def test_recovers_from_overload_at_its_slew_rate(bench):
    for sign in (1, -1):
        r = bench(f"VIN IN 0 PULSE({20 * sign} 0 5m 1u 1u 10m 30m)\n" + FOLLOWER,
                  f"tran 1u 5.1m\nmeas tran t WHEN v(out)={sign} {'FALL' if sign > 0 else 'RISE'}=1")
        assert 10e-6 < r["t"] - 5e-3 < 18e-6


def test_small_step_overshoot_matches_the_two_poles(bench):
    r = bench("VIN IN 0 PULSE(0 10m 1u 1n 1n 50u 100u)\n" + FOLLOWER, "tran 5n 20u\nmeas tran peak MAX v(out)", "VOS=0")
    damping = .5 * math.sqrt(1e6 / 1e6 * 10_050 / 10_000)
    assert r["peak"] / 10e-3 - 1 == pytest.approx(math.exp(-math.pi * damping / math.sqrt(1 - damping**2)), abs=.01)


def test_published_decks_run():
    decks = ROOT / "tests" / "decks"
    r = spice(decks / "ac_noise.cir", decks)
    assert r["gain_1khz"] == pytest.approx(1, abs=1e-3) and r["gain_10mhz"] == pytest.approx(.01, rel=.05)
    assert r["onoise_total"] < 6e-6
    r = spice(decks / "swing.cir", decks)
    assert (r["max_out"], r["min_out"]) == pytest.approx((13.433, -13.433), abs=.01)
    r = spice(decks / "current_limit.cir", decks)
    assert r["max_load_current"] == pytest.approx(.025, rel=1e-3) and r["output_at_overload"] == pytest.approx(.25, rel=1e-3)
