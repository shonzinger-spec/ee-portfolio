from dataclasses import replace
import math

import numpy as np
import pytest

from power_quality import (FilterDesign, FleetConfig, PCCConfig, apply_filter, build_fleet_waveform,
                           distortion_metrics, evaluate_current_limits, harmonic_rms, harmonic_spectrum,
                           ieee519_limits, size_shunt_filter, source_current_share, worst_case_rms)

FLEET, ISC = FleetConfig(), 100_000.0
RATE = 60 * 1024
IL = FLEET.maximum_demand_current_a


@pytest.fixture(scope="module")
def spectrum():
    return harmonic_spectrum(build_fleet_waveform(FLEET)[1], 60, RATE)


def test_fft_recovers_known_components():
    t = np.arange(10 * 1024) / RATE
    wave = np.sqrt(2) * (10 * np.sin(377 * 0 + 2 * np.pi * 60 * t) + 1.0 * np.sin(5 * 2 * np.pi * 60 * t + .4)
                         + .5 * np.sin(50 * 2 * np.pi * 60 * t))
    s = harmonic_spectrum(wave, 60, RATE)
    assert (s[1], s[5], s[50]) == pytest.approx((10, 1, .5)) and s[2] < 1e-9
    m = distortion_metrics(s, 20)
    assert m["thd_percent"] == pytest.approx(10 * math.sqrt(1.25))
    assert m["tdd_percent"] == pytest.approx(5 * math.sqrt(1.25))


def test_fleet_current_by_hand(spectrum):
    # 30 kW at 480 V and 0.99: 36.449 A each.
    assert IL == pytest.approx(100 * 30_000 / (math.sqrt(3) * 480 * .99))
    assert spectrum[1] == pytest.approx(IL, rel=1e-3)
    assert spectrum[5] == pytest.approx(.04 * IL) and spectrum[49] == pytest.approx(.001 * IL)
    fractions = [.04, .03, .015, .012, .008, .007, .004, .0035, .002, .0018, .001]
    assert harmonic_rms(spectrum) == pytest.approx(IL * math.sqrt(sum(f * f for f in fractions)))


def test_staggering_cancels_switching_ripple_but_not_low_harmonics(spectrum):
    together = harmonic_spectrum(build_fleet_waveform(replace(FLEET, interleaving_groups=1))[1], 60, RATE, 400)
    staggered = harmonic_spectrum(build_fleet_waveform(FLEET)[1], 60, RATE, 400)
    assert together[333] == pytest.approx(250, rel=.01) and staggered[333] < 1
    assert harmonic_rms(together) == pytest.approx(harmonic_rms(staggered))


@pytest.mark.parametrize("ratio, tdd, fifth", [(19.9, 5, 4), (20, 8, 7), (49.9, 8, 7), (50, 12, 10), (100, 15, 12), (1000, 20, 15)])
def test_limit_rows(ratio, tdd, fifth):
    row = ieee519_limits(ratio * 1000, 1000, .48)
    assert row["tdd_limit_percent"] == tdd and row["order_band_limits_percent_il"][0] == fifth
    assert ieee519_limits(ratio * 1000, 1000, .48, generation_equipment=True)["tdd_limit_percent"] == 5


def test_limit_per_order():
    row = ieee519_limits(30_000, 1000, .48)
    limits = {h: v["limit_percent_il"] for h, v in evaluate_current_limits({1: 1000.0}, 1000, row)["individual"].items()}
    assert [limits[h] for h in (3, 9, 11, 16, 17, 22, 23, 34, 35, 50)] == [7, 7, 3.5, 3.5, 2.5, 2.5, 1, 1, .5, .5]
    assert [limits[h] for h in (2, 4, 6, 8, 10)] == [3.5, 3.5, 3.5, 7, 7]


def test_pass_needs_every_order_and_the_total():
    row = ieee519_limits(30_000, 1000, .48)
    ok = evaluate_current_limits({5: 50.0}, 1000, row)
    assert ok["tdd_percent"] == pytest.approx(5) and ok["tdd_pass"] and ok["all_individual_pass"]
    one = evaluate_current_limits({5: 75.0}, 1000, row)
    assert one["tdd_pass"] and not one["all_individual_pass"] and not one["individual"][5]["pass"]
    total = evaluate_current_limits({5: 65.0, 7: 65.0}, 1000, row)
    assert total["all_individual_pass"] and not total["tdd_pass"]


def test_filter_parts_by_hand():
    d = FilterDesign(4.5, 600, 480, 60)
    w = 2 * math.pi * 60
    assert 480**2 * w * d.capacitance_f == pytest.approx(600e3)
    assert w * 4.5 * d.inductance_h == pytest.approx(1 / (w * 4.5 * d.capacitance_f))
    assert w * 4.5 * d.inductance_h / d.resistance_ohm == pytest.approx(30)
    # Three phases, each a capacitor and inductor in series across 277 V.
    assert d.supplied_kvar * 1e3 == pytest.approx(480**2 / (1 / (w * d.capacitance_f) - w * d.inductance_h))


@pytest.mark.parametrize("error", [0.0, -.1])
def test_current_divides_between_filter_and_grid(error):
    d = FilterDesign(4.5, 600, 480, 60)
    for h in (2, 4.2, 5, 25):
        w = 2 * math.pi * 60 * h
        grid = 480 / math.sqrt(3) / ISC * (.1 + 1j * h * math.sqrt(.99))
        branch = d.resistance_ohm + 1j * w * d.inductance_h + 1 / (1j * w * d.capacitance_f * (1 + error))
        volts = 1 / (1 / grid + 1 / branch)
        assert source_current_share(h, d, ISC, .1, error) == pytest.approx(abs(volts / grid))


def test_filter_leaves_the_fundamental_alone(spectrum):
    d = FilterDesign(4.5, 600, 480, 60)
    f = apply_filter(spectrum, d, ISC)
    assert f[1] == spectrum[1] and f[5] == pytest.approx(spectrum[5] * source_current_share(5, d, ISC))


def test_exact_tuning_to_the_fifth_fails_with_real_parts(spectrum):
    exact = FilterDesign(5.0, 600, 480, 60)
    base = harmonic_rms(spectrum)
    assert harmonic_rms(apply_filter(spectrum, exact, ISC)) < .6 * base
    assert harmonic_rms(apply_filter(spectrum, exact, ISC, capacitance_error=-.1)) > 1.1 * base
    assert worst_case_rms(spectrum, exact, ISC) > 2 * base


def test_chosen_filter_helps_in_every_case(spectrum):
    d = size_shunt_filter(spectrum, 480, 60, ISC)
    base = harmonic_rms(spectrum)
    assert d.tuned_order < 4.8 and d.kvar <= 600
    results = [harmonic_rms(apply_filter(spectrum, d, g * ISC, .1, e)) for g in np.linspace(.5, 2, 7) for e in np.linspace(-.2, .1, 7)]
    assert max(results) < .9 * base
    assert worst_case_rms(spectrum, d, ISC) == pytest.approx(max(results), rel=.02)
    for order in (4.0, 4.3, 4.8, 5.0):
        assert worst_case_rms(spectrum, d, ISC) <= worst_case_rms(spectrum, replace(d, tuned_order=order), ISC)


def test_waveform_is_repeatable():
    np.testing.assert_array_equal(build_fleet_waveform(FLEET)[1], build_fleet_waveform(FLEET)[1])


@pytest.mark.parametrize("name", list(vars(FLEET)))
def test_fleet_settings_refuse_missing_and_negative_values(name):
    for bad in (math.nan, -1):
        with pytest.raises(ValueError):
            replace(FLEET, **{name: bad})


def test_other_bad_input_is_refused(spectrum):
    for change in (dict(charger_count=2.5), dict(power_factor=1.1), dict(switching_hz=40_000.0), dict(switching_hz=20_001.0)):
        with pytest.raises(ValueError):
            replace(FLEET, **change)
    with pytest.raises(ValueError, match="finite"):
        PCCConfig(short_circuit_current_a=math.nan)
    t = np.arange(10_300) / RATE
    with pytest.raises(ValueError, match="whole number"):
        harmonic_spectrum(np.sin(2 * np.pi * 60 * t), 60, RATE)
    with pytest.raises(ValueError, match="Nyquist"):
        harmonic_spectrum(np.zeros(640), 60, 60 * 64)
    for call in (lambda: distortion_metrics(spectrum, math.nan), lambda: evaluate_current_limits(spectrum, 0, ieee519_limits(1e5, 1e3, .48)),
                 lambda: ieee519_limits(math.nan, 1e3, .48)):
        with pytest.raises(ValueError, match="positive"):
            call()
