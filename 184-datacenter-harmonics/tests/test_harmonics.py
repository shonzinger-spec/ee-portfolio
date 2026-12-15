import csv
import json

import numpy as np
import pytest

from harmonics import (
    DEFAULT_HARMONIC_PROFILE_PU,
    Network,
    Scenario,
    _current_band_limit,
    _spectrum_from_wave,
    analyze,
    current_spectra,
    limit_row,
    write_results,
)


def test_coherent_fft_recovers_rms_fundamental_and_fifth_harmonic():
    samples_per_cycle = 256
    cycles = 10
    t = np.arange(samples_per_cycle * cycles) / samples_per_cycle
    waveform = np.sqrt(2) * 12.0 * np.sin(2 * np.pi * t) + np.sqrt(2) * 2.0 * np.sin(2 * np.pi * 5 * t)
    spectrum = _spectrum_from_wave(waveform, samples_per_cycle, 10)
    assert abs(spectrum[1]) == pytest.approx(12.0, rel=1e-10)
    assert abs(spectrum[5]) == pytest.approx(2.0, rel=1e-10)


def test_synthetic_rack_fft_recovers_configured_harmonic_ratio():
    scenario = Scenario(rack_count=1, cycles=8, samples_per_cycle=256, rack_load_min_kw=90, rack_load_max_kw=90, fundamental_power_factor=1.0, diversity_phase_jitter_rad=0)
    _, orders, phasors = current_spectra(scenario, ((5, 0.2),))
    assert orders[1] == 1 and orders[5] == 5
    assert abs(phasors[0, 0, 5]) / abs(phasors[0, 0, 1]) == pytest.approx(0.2, rel=1e-10)


def test_current_limit_row_boundaries_and_even_harmonic_derating():
    assert limit_row(19.99)["tdd_pct_il"] == 5.0
    assert limit_row(20.0)["tdd_pct_il"] == 8.0
    assert limit_row(49.99)["tdd_pct_il"] == 8.0
    assert limit_row(50.0)["tdd_pct_il"] == 12.0
    row = limit_row(40.0)
    assert _current_band_limit(5, row) == 7.0
    assert _current_band_limit(6, row) == 3.5
    with pytest.raises(ValueError, match="Isc/IL"):
        limit_row(0)


def test_higher_source_reactance_increases_pcc_voltage_distortion():
    scenario = Scenario(rack_count=9, rack_load_min_kw=80, rack_load_max_kw=100)
    _, base = analyze(scenario, Network())
    _, higher = analyze(scenario, Network(source_x_ohm=0.04))
    base_thd = max(base["pcc_voltage_thd_pct_by_phase"].values())
    higher_thd = max(higher["pcc_voltage_thd_pct_by_phase"].values())
    assert higher_thd > base_thd


def test_report_is_deterministic_and_reports_pcc_and_internal_nodes():
    rows1, summary1 = analyze()
    rows2, summary2 = analyze()
    assert summary1 == summary2
    assert {r["node"] for r in rows1} >= {"PCC", "transformer_secondary", "pdu_zone_1", "busway_zone_1", "rack_01"}
    pcc = [r for r in rows1 if r["node"] == "PCC"]
    assert len(pcc) == 3 * 49
    assert summary1["screen_type"].startswith("single coherent")
    assert summary1["pcc_combined_screen_pass"] == (summary1["pcc_voltage_screen_pass"] and summary1["pcc_current_screen_pass"])
    neutral = [r for r in rows1 if r["node"] == "PCC_neutral"]
    assert max(r["current_a_rms"] for r in neutral if r["harmonic"] % 3 == 0) > max(
        r["current_a_rms"] for r in neutral if r["harmonic"] % 3 != 0
    )


def test_invalid_profile_or_network_fails():
    with pytest.raises(ValueError, match="orders 2..50"):
        analyze(profile=((51, 0.1),))
    with pytest.raises(ValueError, match="source_x_ohm"):
        analyze(network=Network(source_x_ohm=-0.1))
    with pytest.raises(ValueError, match="source voltage harmonics"):
        analyze(network=Network(source_voltage_harmonics_pct=((1, 2.0),)))


def test_writer_emits_csv_json_svg(tmp_path):
    rows, summary = analyze(profile=DEFAULT_HARMONIC_PROFILE_PU)
    write_results(tmp_path, rows, summary)
    with (tmp_path / "harmonics.csv").open(newline="", encoding="utf-8") as stream:
        parsed = list(csv.DictReader(stream))
    stored = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert len(parsed) == len(rows)
    assert stored["isc_over_il"] > 0
    assert (tmp_path / "pcc_harmonics.svg").read_text(encoding="utf-8").startswith("<?xml")
