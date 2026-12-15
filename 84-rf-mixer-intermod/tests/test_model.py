import json
import subprocess
import sys

import pytest

from rfmixer.model import Config, DEFAULT_COEFFICIENTS, products, summary


def _coeffs(**overrides):
    values = list(DEFAULT_COEFFICIENTS)
    for order, value in overrides.items():
        values[int(order)] = value
    return tuple(values)


def test_first_order_terms_preserve_input_tone_amplitudes():
    cfg = Config(coefficients_v_per_v_order=_coeffs(**{"1": 1.0, "2": 0.0, "3": 0.0, "4": 0.0, "5": 0.0, "6": 0.0, "7": 0.0}))
    lines = products(cfg)
    rf = next(p for p in lines if p.frequency_hz == cfg.rf_hz)
    lo = next(p for p in lines if p.frequency_hz == cfg.lo_hz)
    assert rf.peak_voltage_v == pytest.approx(cfg.rf_vpeak_v)
    assert lo.peak_voltage_v == pytest.approx(cfg.lo_vpeak_v)


def test_second_order_polynomial_produces_expected_difference_frequency():
    coeffs = _coeffs(**{"1": 0.0, "2": 0.08, "3": 0.0, "4": 0.0, "5": 0.0, "6": 0.0, "7": 0.0})
    cfg = Config(coefficients_v_per_v_order=coeffs)
    line = next(p for p in products(cfg) if p.frequency_hz == cfg.desired_if_hz)
    expected = 0.08 * cfg.rf_vpeak_v * cfg.lo_vpeak_v
    assert line.peak_voltage_v == pytest.approx(expected)
    assert line.orders == (2,)
    assert line.desired_if and line.in_if_band


def test_prompt_example_third_and_fifth_order_products_are_present():
    lines = products()
    rf_third = next(p for p in lines if "2*fRF - fLO" in p.mixing_terms)
    lo_fifth = next(p for p in lines if "-2*fRF + 3*fLO" in p.mixing_terms)
    assert rf_third.frequency_hz == pytest.approx(2*2.45e9 - 2.40e9)
    assert 3 in rf_third.orders
    assert lo_fifth.frequency_hz == pytest.approx(3*2.40e9 - 2*2.45e9)
    assert 5 in lo_fifth.orders


def test_if_band_separates_desired_conversion_from_spurs():
    cfg = Config()
    lines = products(cfg)
    wanted = next(p for p in lines if p.desired_if)
    spurs = [p for p in lines if p.in_band_spur]
    assert wanted.frequency_hz == pytest.approx(50e6)
    assert {round(p.frequency_hz/1e6) for p in spurs} == {100, 150}
    assert summary(cfg)["spurs_inside_if_band"] == 2


def test_zero_input_tone_removes_mixed_difference_product():
    cfg = Config(lo_vpeak_v=0.0, coefficients_v_per_v_order=_coeffs(**{"1": 0.0, "2": 0.08, "3": 0.0, "4": 0.0, "5": 0.0, "6": 0.0, "7": 0.0}))
    assert all(p.frequency_hz != cfg.desired_if_hz or p.peak_voltage_v == 0 for p in products(cfg))


def test_constant_polynomial_offset_is_reported_as_dc():
    coeffs = list(_coeffs(**{"1": 0.0, "2": 0.0, "3": 0.0, "4": 0.0, "5": 0.0, "6": 0.0, "7": 0.0}))
    coeffs[0] = 0.25
    dc = next(p for p in products(Config(coefficients_v_per_v_order=tuple(coeffs))) if p.frequency_hz == 0)
    assert dc.peak_voltage_v == pytest.approx(0.25)


def test_invalid_inputs_are_rejected():
    with pytest.raises(ValueError):
        products(Config(rf_hz=0))
    with pytest.raises(ValueError):
        products(Config(if_high_hz=10e6, if_low_hz=20e6))
    with pytest.raises(ValueError):
        products(Config(coefficients_v_per_v_order=(0.0, 1.0)))


def test_cli_writes_csv_summary_and_plot(tmp_path):
    subprocess.run([sys.executable, "-m", "rfmixer", "--output", str(tmp_path)], check=True)
    data = json.loads((tmp_path / "summary.json").read_text())
    assert data["polynomial_order_max"] == 7
    assert data["spurs_inside_if_band"] == 2
    assert (tmp_path / "products.csv").stat().st_size > 100
    assert (tmp_path / "spectrum.svg").read_text().startswith("<svg")
