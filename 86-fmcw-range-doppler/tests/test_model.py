import csv
import json
import subprocess
import sys

import pytest

from fmcw.fft import fft_radix2
from fmcw.model import Config, Target, generate_dechirped_cube, range_doppler, simulate


def test_radix2_fft_transforms_impulse_to_flat_spectrum():
    spectrum = fft_radix2([1+0j] + [0j]*7)
    assert spectrum == pytest.approx([1+0j]*8)


def test_fft_places_a_single_complex_tone_in_its_bin():
    import cmath
    n = 16
    tone = [cmath.exp(2j * 3.141592653589793 * 5 * i / n) for i in range(n)]
    spectrum = fft_radix2(tone)
    assert abs(spectrum[5]) == pytest.approx(n)
    assert max(abs(spectrum[i]) for i in range(n) if i != 5) < 1e-10


def test_fft_rejects_non_power_of_two_lengths():
    with pytest.raises(ValueError):
        fft_radix2([1j]*6)


def test_range_and_velocity_resolution_follow_configured_waveform():
    cfg = Config()
    assert cfg.range_resolution_m == pytest.approx(0.299792458)
    assert cfg.range_bin_spacing_m == pytest.approx(cfg.range_resolution_m)
    assert cfg.velocity_bin_spacing_m_s == pytest.approx(0.3802156783)


def test_seeded_noise_cube_is_reproducible():
    cfg = Config()
    assert generate_dechirped_cube(cfg) == generate_dechirped_cube(cfg)
    assert generate_dechirped_cube(Config(seed=cfg.seed + 1)) != generate_dechirped_cube(cfg)


def test_default_processing_detects_both_targets_in_range_and_velocity():
    _, _, _, detections = simulate()
    assert len(detections) == 2
    assert detections[0]["range_m"] == pytest.approx(25.0, abs=0.3)
    assert detections[0]["closing_velocity_m_s"] == pytest.approx(8.0, abs=0.2)
    assert detections[1]["range_m"] == pytest.approx(52.0, abs=0.3)
    assert detections[1]["closing_velocity_m_s"] == pytest.approx(-5.0, abs=0.2)


def test_doppler_axis_sign_matches_closing_velocity_convention():
    _, _, _, detections = simulate()
    assert detections[0]["closing_velocity_m_s"] > 0
    assert detections[1]["closing_velocity_m_s"] < 0


def test_zero_signal_returns_no_false_peak():
    cfg = Config(targets=(), noise_std=0.0)
    _, velocities, matrix = range_doppler(generate_dechirped_cube(cfg), cfg)
    from fmcw.model import extract_peaks
    assert extract_peaks([i*cfg.range_bin_spacing_m for i in range(cfg.samples_per_chirp//2+1)], velocities, matrix, cfg) == []


def test_invalid_target_outside_unambiguous_range_is_rejected():
    cfg = Config(targets=(Target(80.0, 0.0, 1.0),))
    with pytest.raises(ValueError):
        cfg.validate()


def test_cli_writes_map_summary_preview_and_detections(tmp_path):
    subprocess.run([sys.executable, "-m", "fmcw", "--output", str(tmp_path)], check=True)
    report = json.loads((tmp_path / "summary.json").read_text())
    with (tmp_path / "detections.csv").open() as f:
        detections = list(csv.DictReader(f))
    assert report["chirp_count"] == 128
    assert len(detections) == 2
    assert len((tmp_path / "range_doppler.csv").read_text().splitlines()) == 32897
    assert (tmp_path / "range_doppler.svg").read_text().startswith("<svg")
    assert len((tmp_path / "raw_if_preview.csv").read_text().splitlines()) == 129
