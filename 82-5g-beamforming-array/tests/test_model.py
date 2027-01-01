import csv
import json
import math
import subprocess
import sys

import numpy as np
import pytest

from arraybeam.model import (Config, array_factor_power, element_phases, repeated_beam_angles,
                             sample_principal_plane, summarize)
from arraybeam.plots import surface_profile


def pattern(angles, n, spacing, steer, bits):
    """Array pattern written again with arrays of numbers, in wavelengths, without using the model."""
    x = spacing * (np.arange(n) - (n - 1) / 2)
    phase = -2 * np.pi * x * np.sin(np.radians(steer))
    if bits:
        phase = np.round(phase * 2**bits / (2 * np.pi)) * 2 * np.pi / 2**bits
    return abs(np.exp(1j * (2 * np.pi * np.outer(np.sin(np.radians(angles)), x) + phase)).mean(axis=1)) ** 2


CASES = [(64, .5, 45, 9), (64, .5, -23.4, 9), (16, .4, 10, 4), (8, .5, 60, 6), (64, .5, 31, 3), (33, .45, 0, 9)]


@pytest.mark.parametrize("n,d,steer,bits", CASES)
def test_pattern_and_summary_match_a_separate_calculation(n, d, steer, bits):
    cfg = Config(elements=n, spacing_wavelengths=d, steering_angle_deg=steer, phase_bits=bits)
    for angle in (-80, -12.3, steer, 52):
        assert array_factor_power(angle, cfg=cfg) == pytest.approx(pattern(np.array([angle]), n, d, steer, bits)[0], abs=1e-12)
    fine = np.linspace(-90, 90, 360001)
    power = pattern(fine, n, d, steer, bits)
    peak = power.argmax()
    left = right = peak
    while power[left] > power[peak] / 2: left -= 1
    while power[right] > power[peak] / 2: right += 1
    far = abs(np.sin(np.radians(fine)) - np.sin(np.radians(steer))) > 1 / (n * d)
    r = summarize(cfg)
    assert r["peak_angle_deg"] == pytest.approx(fine[peak], abs=0.001)
    assert r["beamwidth_3db_deg"] == pytest.approx(fine[right] - fine[left], abs=0.002)
    assert r["strongest_other_lobe_db"] == pytest.approx(10 * math.log10(power[far].max() / power[peak]), abs=0.001)
    assert r["power_at_steering_angle_vs_ideal"] == pytest.approx(pattern(np.array([steer]), n, d, steer, bits)[0], abs=1e-12)


def test_default_beam():
    r = summarize()
    assert r["peak_angle_deg"] == pytest.approx(45, abs=0.01)
    assert r["beamwidth_3db_deg"] == pytest.approx(math.degrees(0.886 / (32 * math.cos(math.radians(45)))), abs=0.01)
    assert r["strongest_other_lobe_db"] == pytest.approx(-13.2, abs=0.05)
    assert r["phase_step_deg"] == 360 / 512
    assert r["warnings"] == []


def test_fewer_elements_make_a_wider_beam():
    widths = [summarize(Config(elements=n))["beamwidth_3db_deg"] for n in (64, 32, 16, 8)]
    assert widths[1] / widths[0] == pytest.approx(2, abs=0.02)
    assert widths == sorted(widths)


def test_phase_commands_are_rounded_to_the_nearest_setting():
    for bits in (1, 2, 5, 9):
        cfg = Config(phase_bits=bits, steering_angle_deg=33)
        for p in element_phases(cfg):
            steps = p.quantized_phase_deg / cfg.phase_step_deg
            assert steps == round(steps) and 0 <= steps < 2**bits
            assert abs(p.phase_error_deg) <= cfg.phase_step_deg / 2 + 1e-9
            assert (p.quantized_phase_deg - p.phase_error_deg - p.continuous_phase_deg) % 360 == pytest.approx(0, abs=1e-9) or \
                   (p.quantized_phase_deg - p.phase_error_deg - p.continuous_phase_deg) % 360 == pytest.approx(360, abs=1e-9)


def test_element_geometry_and_delay():
    phases = element_phases(Config(elements=8, steering_angle_deg=30, frequency_hz=30e9))
    spacing = 299792458 / 30e9 / 2
    assert phases[1].position_m - phases[0].position_m == pytest.approx(spacing)
    assert sum(p.position_m for p in phases) == pytest.approx(0, abs=1e-15)
    assert phases[-1].equivalent_relative_delay_s == pytest.approx(3.5 * spacing * 0.5 / 299792458)


def test_broadside_commands_zero_phase_and_delay():
    for p in element_phases(Config(steering_angle_deg=0)):
        assert p.continuous_phase_deg == p.quantized_phase_deg == p.equivalent_relative_delay_s == 0


def test_direction_around_the_array_matters_only_through_the_axis():
    cfg = Config()
    assert array_factor_power(90, 45, cfg) == pytest.approx(array_factor_power(45, 0, cfg))
    assert array_factor_power(45, 90, cfg) == pytest.approx(array_factor_power(0, 0, cfg))


def test_sweep_is_normalized_and_has_requested_resolution():
    data = sample_principal_plane(Config(sweep_step_deg=1.0))
    assert len(data) == 181
    assert max(power for _, power in data) == pytest.approx(1.0)
    assert data[0][0] == -90.0 and data[-1][0] == 90.0


def test_summary_does_not_depend_on_the_plotted_step():
    fine, coarse = summarize(), summarize(Config(sweep_step_deg=5))
    assert {k: v for k, v in fine.items() if k != "sweep_sample_count"} == {k: v for k, v in coarse.items() if k != "sweep_sample_count"}


def test_wide_spacing_warns_of_a_second_beam():
    r = summarize(Config(spacing_wavelengths=0.6))
    expected = math.degrees(math.asin(math.sin(math.radians(45)) - 1 / 0.6))
    assert repeated_beam_angles(Config(spacing_wavelengths=0.6)) == pytest.approx([expected])
    assert r["strongest_other_lobe_db"] == pytest.approx(0, abs=1e-6)
    assert r["strongest_other_lobe_deg"] == pytest.approx(expected, abs=0.1)
    assert "spacing is too wide" in r["warnings"][0]
    assert repeated_beam_angles(Config(spacing_wavelengths=0.55)) == []
    assert repeated_beam_angles(Config(spacing_wavelengths=1.0, steering_angle_deg=0)) == [-90, 90]


def test_coarse_phase_settings_are_reported_honestly():
    one = summarize(Config(phase_bits=1))
    assert one["peak_angle_deg"] == pytest.approx(45, abs=0.2)
    assert one["strongest_other_lobe_deg"] == pytest.approx(-45, abs=0.2)
    assert "as strong as the wanted one" in one["warnings"][0]
    two = summarize(Config(phase_bits=2))
    assert two["power_at_steering_angle_vs_ideal"] == pytest.approx(0.806, abs=0.001)
    assert two["phase_rounding_loss_db"] == pytest.approx(0.937, abs=0.003)
    assert "9.9 dB weaker" in two["warnings"][0]


def test_beam_at_the_end_of_the_array_has_no_width():
    r = summarize(Config(steering_angle_deg=89))
    assert r["beamwidth_3db_deg"] is None
    assert any("width is not defined" in w for w in r["warnings"])


@pytest.mark.parametrize("steer", [0, 22.5, 47, 60])
def test_3d_drawing_includes_the_top_of_the_beam(steer):
    profile = surface_profile(Config(steering_angle_deg=steer))
    angle, strength = max(profile, key=lambda p: p[1])
    assert strength > 0.995
    assert 90 - angle == pytest.approx(steer, abs=0.1)


@pytest.mark.parametrize("change", [{"elements": 1}, {"elements": 8.0}, {"elements": float("nan")}, {"phase_bits": 2.5},
                                    {"phase_bits": 0}, {"steering_angle_deg": 90}, {"frequency_hz": float("inf")},
                                    {"spacing_wavelengths": float("nan")}, {"sweep_step_deg": 0}, {"sweep_step_deg": 400}])
def test_bad_settings_are_refused(change):
    with pytest.raises(ValueError):
        summarize(Config(**change))


def test_command_line(tmp_path):
    run = subprocess.run([sys.executable, "-m", "arraybeam", "--output", str(tmp_path), "--elements", "16",
                          "--spacing-wavelengths", "0.6"], check=True, capture_output=True, text=True)
    assert "WARNING: spacing is too wide" in run.stdout
    assert json.loads((tmp_path / "summary.json").read_text())["elements"] == 16
    assert len(list(csv.reader((tmp_path / "element_phases.csv").open()))) == 17
    assert "16-element array" in (tmp_path / "pattern_2d.svg").read_text()
    assert "16 elements, steered to 45" in (tmp_path / "pattern_3d.svg").read_text()
    bad = subprocess.run([sys.executable, "-m", "arraybeam", "--elements", "1"], capture_output=True, text=True)
    assert bad.returncode == 2
