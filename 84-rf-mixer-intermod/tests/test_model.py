import csv
import json
import subprocess
import sys
from dataclasses import replace

import numpy as np
import pytest

from rfmixer.model import Config, products, summary, unwanted_inputs

CFG = Config()


def only(**orders):
    return tuple(orders.get(f"a{k}", 0.0) for k in range(8))


def measured(tones, cfg, grid_hz=10e6):
    """Put the waveform through the polynomial and read its spectrum: no frequency bookkeeping at all."""
    points = 8192
    t = np.arange(points) / points
    x = sum(a * np.cos(2 * np.pi * round(f / grid_hz) * t) for f, a in tones)
    spectrum = np.fft.rfft(sum(c * x**k for k, c in enumerate(cfg.coefficients_v_per_v_order))) / points
    peaks = 2 * abs(spectrum)
    peaks[0] /= 2
    return peaks


@pytest.mark.parametrize("change", [
    {}, {"rf_vpeak_v": 0.9, "lo_vpeak_v": 1.1}, {"rf_hz": 2.3e9}, {"rf_hz": 3e9, "lo_hz": 2e9},
    {"rf_hz": 1e9, "lo_hz": 0.5e9}, {"rf_hz": 2.4e9}, {"lo_vpeak_v": 0.0},
    {"coefficients_v_per_v_order": (0.25, 1, -0.3, 0.2, -0.1, 0.05, 0.02, -0.01), "rf_vpeak_v": 0.7},
    {"coefficients_v_per_v_order": (0.25, 1, -0.3, 0.2, -0.1, 0.05, 0.02, -0.01), "rf_hz": 3e9, "lo_hz": 2e9},
])
def test_every_line_matches_the_spectrum_of_the_waveform(change):
    cfg = replace(CFG, **change)
    peaks = measured([(cfg.rf_hz, cfg.rf_vpeak_v), (cfg.lo_hz, cfg.lo_vpeak_v)], cfg)
    listed = np.zeros_like(peaks)
    for p in products(cfg):
        listed[round(p.frequency_hz / 10e6)] += p.peak_voltage_v
        assert p.peak_dbv == pytest.approx(20 * np.log10(p.peak_voltage_v))
    assert listed == pytest.approx(peaks, abs=1e-12)


def test_wanted_output_by_hand():
    cfg = replace(CFG, coefficients_v_per_v_order=only(a2=0.08))
    line = next(p for p in products(cfg) if p.desired_if)
    assert line.frequency_hz == 50e6
    assert line.peak_voltage_v == pytest.approx(0.08 * 0.02 * 0.5)
    assert line.orders == (2,) and line.mixing_terms == ("fRF - fLO",)


def test_terms_and_orders_are_listed():
    lines = {p.mixing_terms: p for p in products(CFG)}
    assert lines["2*fRF - fLO",].frequency_hz == pytest.approx(2.5e9)
    assert lines["2*fRF - fLO",].orders == (3, 5, 7)
    assert lines["-2*fRF + 3*fLO",].frequency_hz == pytest.approx(2.3e9)
    assert lines["-2*fRF + 3*fLO",].orders == (5, 7)


def test_if_band_separates_wanted_output_from_spurs():
    lines = products(CFG)
    assert [p.frequency_hz for p in lines if p.in_band_spur] == pytest.approx([100e6, 150e6])
    r = summary(CFG)
    assert r["spurs_inside_if_band"] == 2 and r["lines_inside_if_band"] == 3
    assert r["strongest_in_band_spur_dbv_peak"] == max(p.peak_dbv for p in lines if p.in_band_spur)
    assert r["interference_on_wanted_if_dbv_peak"] is None and r["warnings"] == []
    narrow = replace(CFG, if_high_hz=60e6)
    assert summary(narrow)["spurs_inside_if_band"] == 0
    assert summary(narrow)["strongest_in_band_spur_dbv_peak"] is None
    assert "outside the IF band" in summary(replace(CFG, if_low_hz=60e6))["warnings"][0]


def test_interference_on_top_of_the_wanted_output_is_reported():
    cfg = replace(CFG, rf_hz=3e9, lo_hz=2e9, if_low_hz=0.9e9, if_high_hz=1.1e9)
    line = next(p for p in products(cfg) if p.desired_if)
    assert set(line.mixing_terms) == {"fRF - fLO", "-fRF + 2*fLO", "3*fRF - 4*fLO"}
    # Move the input slightly, so that the terms separate and can be read one by one.
    apart = {p.mixing_terms: p.peak_voltage_v for p in products(replace(cfg, rf_hz=3.01e9))}
    assert line.wanted_voltage_v == pytest.approx(apart["fRF - fLO",])
    assert line.interference_voltage_v == pytest.approx(apart["-fRF + 2*fLO",] + apart["3*fRF - 4*fLO",])
    r = summary(cfg)
    assert "18.6 dB below" in r["warnings"][0]
    assert r["wanted_if_dbv_peak"] - r["interference_on_wanted_if_dbv_peak"] == pytest.approx(18.6, abs=0.05)


def test_every_unwanted_input_really_comes_out_at_the_wanted_if():
    found = unwanted_inputs(CFG)
    checked = 0
    wanted = summary(CFG)["wanted_if_dbv_peak"]
    for item in found:
        grid = 5e6
        if item.input_hz % grid > 1e-3 or item.relative_to_wanted_db < -120:
            continue
        alone = replace(CFG, rf_hz=item.input_hz)
        hits = [p for p in products(alone) if abs(p.frequency_hz - 50e6) < 1]
        assert len(hits) == 1
        peaks = measured([(item.input_hz, 0.02), (2.4e9, 0.5)], CFG, grid)
        assert peaks[10] == pytest.approx(hits[0].peak_voltage_v, abs=1e-12)
        if len(hits[0].mixing_terms) == 1:
            assert item.relative_to_wanted_db == pytest.approx(hits[0].peak_dbv - wanted, abs=0.01)
            checked += 1
    assert checked >= 8


def test_image_and_half_if():
    found = {u.mixing_term: u for u in unwanted_inputs(CFG) if u.input_hz < 2.45e9 and u.input_hz > 2.3e9}
    assert found["fIN - fLO"].input_hz == 2.35e9 and found["fIN - fLO"].is_image
    assert found["fIN - fLO"].relative_to_wanted_db == pytest.approx(0)
    assert summary(CFG)["image_input_hz"] == 2.35e9
    assert summary(replace(CFG, rf_hz=2.35e9))["image_input_hz"] == 2.45e9
    both = [u.input_hz for u in unwanted_inputs(CFG) if u.mixing_term == "2*fIN - 2*fLO"]
    assert sorted(both) == [2.375e9, 2.425e9]
    assert unwanted_inputs(replace(CFG, rf_hz=2.4e9)) == []


def test_equal_frequencies_are_not_split_by_rounding():
    cfg = replace(CFG, rf_hz=1e10 / 3, lo_hz=1e10 / 6)
    lines = products(cfg)
    assert min(b.frequency_hz - a.frequency_hz for a, b in zip(lines, lines[1:])) > 1e6
    assert len(lines) == 15


def test_absent_signals_are_not_listed():
    assert len(products(replace(CFG, rf_vpeak_v=0))) == 8
    assert "no wanted IF signal" in summary(replace(CFG, lo_vpeak_v=0))["warnings"][-1]
    dc = products(replace(CFG, coefficients_v_per_v_order=only(a0=0.25)))
    assert len(dc) == 1 and dc[0].frequency_hz == 0 and dc[0].peak_voltage_v == 0.25


def test_terms_that_cancel_are_not_listed():
    # The cubic term returns 3/4 * a3 * A**3 at the input frequency, which here equals -A.
    cfg = replace(CFG, rf_vpeak_v=0.5, lo_vpeak_v=0.0, coefficients_v_per_v_order=only(a1=1.0, a3=-1 / (0.75 * 0.25)))
    assert [p.mixing_terms for p in products(cfg)] == [("3*fRF",)]


@pytest.mark.parametrize("change", [
    {"rf_hz": 0}, {"lo_hz": float("nan")}, {"rf_vpeak_v": -1}, {"if_high_hz": 10e6}, {"coefficients_v_per_v_order": (0.0, 1.0)},
    {"coefficients_v_per_v_order": only(a1=float("inf"))}, {"frequency_tolerance_hz": 1e6}])
def test_bad_settings_are_refused(change):
    with pytest.raises(ValueError):
        products(replace(CFG, **change))


def test_command_line(tmp_path):
    run = subprocess.run([sys.executable, "-m", "rfmixer", "--output", str(tmp_path), "--rf-ghz", "3", "--lo-ghz", "2",
                          "--if-low-mhz", "900", "--if-high-mhz", "1100"], check=True, capture_output=True, text=True)
    assert "WARNING: unwanted products land exactly" in run.stdout
    assert json.loads((tmp_path / "summary.json").read_text())["image_input_hz"] == 1e9
    with (tmp_path / "unwanted_inputs.csv").open() as f:
        assert any(row["image"] == "True" and float(row["input_mhz"]) == 1000 for row in csv.DictReader(f))
    assert "#ff9f43" in (tmp_path / "spectrum.svg").read_text()
    bad = subprocess.run([sys.executable, "-m", "rfmixer", "--coefficients", "1,x"], capture_output=True, text=True)
    assert bad.returncode == 2
