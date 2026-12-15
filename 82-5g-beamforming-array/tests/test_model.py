import json
import subprocess
import sys

import pytest

from arraybeam.model import Config, array_factor_power, element_phases, sample_principal_plane, summarize


def test_default_64_element_array_steers_to_45_degrees():
    cfg = Config()
    report = summarize(cfg)
    assert report["elements"] == 64
    assert report["peak_angle_deg"] == pytest.approx(45.0, abs=0.1)
    assert report["max_abs_phase_quantization_error_deg"] <= cfg.phase_step_deg / 2 + 1e-9
    assert report["sampled_3db_beamwidth_deg"] > 0


def test_phase_geometry_matches_half_wavelength_spacing():
    cfg = Config(elements=8, spacing_wavelengths=0.5, steering_angle_deg=30)
    phases = element_phases(cfg)
    assert phases[1].position_m - phases[0].position_m == pytest.approx(0.5 * cfg.wavelength_m)
    assert phases[0].equivalent_relative_delay_s == pytest.approx(-phases[-1].equivalent_relative_delay_s)
    assert phases[0].quantized_phase_deg != phases[1].quantized_phase_deg


def test_broadside_commands_zero_phase_and_delay():
    phases = element_phases(Config(steering_angle_deg=0))
    assert all(p.continuous_phase_deg == 0 for p in phases)
    assert all(p.quantized_phase_deg == 0 for p in phases)
    assert all(p.equivalent_relative_delay_s == 0 for p in phases)


def test_negative_scan_is_mirrored_and_steers_correctly():
    positive = summarize(Config(steering_angle_deg=35))
    negative = summarize(Config(steering_angle_deg=-35))
    assert positive["peak_angle_deg"] == pytest.approx(35.0, abs=0.1)
    assert negative["peak_angle_deg"] == pytest.approx(-35.0, abs=0.1)
    assert positive["sampled_3db_beamwidth_deg"] == pytest.approx(negative["sampled_3db_beamwidth_deg"])


def test_sampling_is_normalized_and_has_requested_resolution():
    data = sample_principal_plane(Config(sweep_step_deg=1.0))
    assert len(data) == 181
    assert max(power for _, power in data) == pytest.approx(1.0)
    assert data[0][0] == -90.0 and data[-1][0] == 90.0


def test_invalid_configuration_is_rejected():
    with pytest.raises(ValueError):
        element_phases(Config(elements=1))
    with pytest.raises(ValueError):
        element_phases(Config(steering_angle_deg=90))
    with pytest.raises(ValueError):
        element_phases(Config(frequency_hz=float("inf")))


def test_cli_writes_phase_table_patterns_and_summary(tmp_path):
    subprocess.run([sys.executable, "-m", "arraybeam", "--output", str(tmp_path)], check=True)
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["elements"] == 64
    assert summary["peak_angle_deg"] == pytest.approx(45.0, abs=0.1)
    assert (tmp_path / "element_phases.csv").read_text().count("\n") == 65
    for name in ("principal_plane.csv", "pattern_2d.svg", "pattern_3d.svg"):
        assert (tmp_path / name).is_file()
        assert (tmp_path / name).stat().st_size > 100
