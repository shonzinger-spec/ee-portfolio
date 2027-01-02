import csv
import json
import math
import subprocess
import sys
from dataclasses import replace

import numpy as np
import pytest

from fmcw.fft import fft_radix2
from fmcw.model import (Config, Target, apparent_velocity, extract_peaks, generate_dechirped_cube, noise_floor,
                        range_doppler, simulate, target_report)

CFG = Config()


def quick_map(targets, cfg=CFG, noise=0.04, seed=1):
    """The same map made with numpy: echoes, windows and FFT written again."""
    m, n = np.arange(cfg.chirps)[:, None], np.arange(cfg.samples_per_chirp)
    cube = np.zeros((cfg.chirps, cfg.samples_per_chirp), complex)
    for r, v, a in targets:
        cube += a * np.exp(2j * np.pi * (2 * 500e6 / 40e-6 * r / 299792458 * n / 12.8e6 + 2 * v * 77e9 / 299792458 * m * 40e-6))
    rng = np.random.default_rng(seed)
    cube += noise * (rng.normal(size=cube.shape) + 1j * rng.normal(size=cube.shape)) / math.sqrt(2)
    wn, wm = np.hanning(cube.shape[1]), np.hanning(cube.shape[0])
    f = np.fft.fft2(cube * wn * wm[:, None]) / wn.sum() / wm.sum()
    return abs(np.fft.fftshift(f, axes=0)[:, :cube.shape[1] // 2 + 1]).T


AXES = ([k * 0.299792458 for k in range(257)], [(k - 64) * CFG.velocity_bin_spacing_m_s for k in range(128)])


def find(targets, **settings):
    return extract_peaks(*AXES, quick_map(targets, **settings).tolist(), CFG)


def test_fft_matches_numpy():
    rng = np.random.default_rng(3)
    for n in (1, 2, 16, 512):
        x = rng.normal(size=n) + 1j * rng.normal(size=n)
        assert fft_radix2(list(x)) == pytest.approx(np.fft.fft(x), abs=1e-10)
    with pytest.raises(ValueError):
        fft_radix2([1j] * 6)


def test_resolution_and_limits_by_hand():
    assert CFG.range_resolution_m == pytest.approx(0.299792458)
    assert CFG.range_bin_spacing_m == pytest.approx(0.299792458)
    wavelength = 299792458 / 77e9
    assert CFG.velocity_bin_spacing_m_s == pytest.approx(wavelength / 2 / (128 * 40e-6))
    assert CFG.max_unambiguous_velocity_m_s == pytest.approx(wavelength / 4 / 40e-6)
    assert CFG.max_unambiguous_range_m == pytest.approx(256 * 0.299792458)


def test_map_matches_numpy():
    cfg = replace(CFG, noise_std=0.0)
    ranges, velocities, matrix = range_doppler(generate_dechirped_cube(cfg), cfg)
    assert np.array(matrix) == pytest.approx(quick_map([(25, 8, .7), (52, -5, .45)], noise=0), abs=1e-12)
    assert ranges == pytest.approx(AXES[0])
    assert velocities == pytest.approx(AXES[1])


def test_noise_is_repeatable_and_has_the_stated_level():
    cfg = replace(CFG, targets=())
    cube = np.array(generate_dechirped_cube(cfg))
    assert np.array_equal(cube, generate_dechirped_cube(cfg))
    assert not np.array_equal(cube, generate_dechirped_cube(replace(cfg, seed=2)))
    assert np.mean(abs(cube)**2) == pytest.approx(0.04**2, rel=0.02)
    m = quick_map([(25, 8, .7)])
    assert noise_floor(m.tolist()) == pytest.approx(np.mean(quick_map([])[1:-1]**2), rel=0.03)


def test_default_targets_are_measured_between_cells():
    found = simulate()[3]
    assert len(found) == 2
    for p, t in zip(found, CFG.targets):
        assert p["range_m"] == pytest.approx(t.range_m, abs=0.01)
        assert p["closing_velocity_m_s"] == pytest.approx(t.closing_velocity_m_s, abs=0.01)
        assert p["normalized_amplitude"] == pytest.approx(t.amplitude, rel=0.01)
    assert found[1]["relative_level_db"] == pytest.approx(20 * math.log10(.45 / .7), abs=0.1)


def test_empty_road_shows_nothing():
    assert simulate(replace(CFG, targets=()))[3] == []
    assert simulate(replace(CFG, targets=(), noise_std=0.0))[3] == []
    assert sum(len(find([], seed=s, noise=10.0 ** (s % 5 - 2))) for s in range(40)) <= 1


def test_false_alarm_rate_is_what_was_asked_for():
    cfg = replace(CFG, false_alarms_per_map=1.0)
    alarms = [len(extract_peaks(*AXES, quick_map([], seed=s).tolist(), cfg, max_peaks=100)) for s in range(60)]
    assert 0.4 < np.mean(alarms) < 1.3


def test_weak_far_target_beside_a_strong_near_one():
    for level in (0.1, 0.01, 0.004):
        found = find([(10, 0, 1.0), (60, 5, level)])
        assert len(found) == 2
        assert found[1]["range_m"] == pytest.approx(60, abs=0.05)
        assert found[1]["normalized_amplitude"] == pytest.approx(level, rel=0.15)


def test_strong_target_does_not_create_false_ones():
    for noise in (0.04, 1e-6):
        for r, v in ((10.0, 0.0), (33.33, 11.7), (47.1, -24.2), (70.02, 24.3)):
            assert len(find([(r, v, 1.0)], noise=noise)) == 1


def test_close_targets():
    assert [round(p["range_m"], 1) for p in sorted(find([(25, 8, .7), (26, 8, .7)]), key=lambda p: p["range_m"])] == [25.0, 26.0]
    assert len(find([(25, 8, .7), (25, 10, .7)])) == 2
    weak = find([(10, 0, 1.0), (11.5, 0, .05)])
    assert len(weak) == 2 and weak[1]["range_m"] == pytest.approx(11.5, abs=0.1)
    assert len(find([(25, 8, .7), (25.15, 8, .7)])) == 1


def test_fast_target_is_shown_at_the_wrong_speed_and_reported():
    span = 2 * CFG.max_unambiguous_velocity_m_s
    assert apparent_velocity(30, CFG) == pytest.approx(30 - span)
    assert apparent_velocity(-30, CFG) == pytest.approx(span - 30)
    assert apparent_velocity(-5, CFG) == pytest.approx(-5)
    cfg = replace(CFG, targets=(Target(25, 30, .7), Target(50, 2, .5), Target(70, 2, 1e-5)))
    found = simulate(cfg)[3]
    assert found[0]["closing_velocity_m_s"] == pytest.approx(30 - span, abs=0.01)
    fast, slow, lost = target_report(found, cfg)
    assert fast["detected"] and fast["velocity_folded"]
    assert slow["detected"] and not slow["velocity_folded"]
    assert not lost["detected"]


def test_list_is_cut_at_the_requested_length():
    targets = [(10 + 8*k, k, .5 + .05*k) for k in range(5)]
    found = extract_peaks(*AXES, quick_map(targets).tolist(), CFG, max_peaks=2)
    assert [round(p["range_m"]) for p in found] == [42, 34]


@pytest.mark.parametrize("change", [
    {"targets": (Target(80.0, 0.0, 1.0),)}, {"targets": (Target(math.nan, 0.0, 1.0),)}, {"targets": (Target(5, 0, -1),)},
    {"noise_std": -1}, {"noise_std": math.nan}, {"chirps": 100}, {"chirps": math.nan}, {"chirps": 128.0}, {"seed": math.nan},
    {"false_alarms_per_map": 0}, {"sample_rate_hz": 12.7e6}, {"bandwidth_hz": 0}])
def test_bad_settings_are_refused(change):
    with pytest.raises(ValueError):
        replace(CFG, **change).validate()


def test_command_line(tmp_path):
    run = subprocess.run([sys.executable, "-m", "fmcw", "--output", str(tmp_path), "--targets-json", "[[25,30,0.7],[60,1,0.00001]]"],
                         check=True, capture_output=True, text=True)
    assert "target at 60 m was not found" in run.stdout
    assert "closes at 30 m/s but shows -18.67 m/s" in run.stdout
    with (tmp_path / "detections.csv").open() as f:
        assert len(list(csv.DictReader(f))) == 1
    assert json.loads((tmp_path / "summary.json").read_text())["chirp_count"] == 128
    assert len((tmp_path / "range_doppler.csv").read_text().splitlines()) == 32897
    assert (tmp_path / "range_doppler.svg").read_text().startswith("<svg")
    bad = subprocess.run([sys.executable, "-m", "fmcw", "--targets-json", "[[90,1,1]]"], capture_output=True, text=True)
    assert bad.returncode == 2
