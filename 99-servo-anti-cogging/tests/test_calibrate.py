"""Calibration cycle: harmonic recovery, direction pairing, coverage."""

import numpy as np
import pytest

from servo_cogging import (CalibrationConfig, DriveConfig, PlantConfig,
                           angle_harmonics, cogging_torque, run_calibration)
from servo_cogging.calibrate import bandlimit, pair_directions
from servo_cogging.plant import TWO_PI

PLANT = PlantConfig()
DRIVE = DriveConfig()
CAL = CalibrationConfig(revolutions_per_direction=2, skip_revolutions=1,
                        passes=1)          # fast config for unit tests


def _run(**kw):
    cfg = CalibrationConfig(**{**{"revolutions_per_direction": 2,
                                  "skip_revolutions": 1, "passes": 1}, **kw})
    return run_calibration(PLANT, DRIVE, cfg,
                           cogging_truth_fn=lambda th: cogging_torque(PLANT, th))


@pytest.fixture(scope="module")
def full_map():
    return run_calibration(PLANT, DRIVE, CalibrationConfig(),
                           cogging_truth_fn=lambda th: cogging_torque(PLANT, th))


def test_two_pass_map_recovers_harmonics(full_map):
    res = full_map
    est = angle_harmonics(res.map.theta_centers_rad, -res.map.values_nm,
                          360, n_bins=res.map.n_bins)
    for order, amp in zip(PLANT.harmonic_orders, PLANT.harmonic_amplitudes_nm):
        assert abs(est[order - 1] - amp) <= 0.35e-3
    assert res.bin_residual_rms_nm <= 0.30e-3
    assert abs(res.dc_residual_nm) <= 0.02e-3


def test_map_stores_negated_estimate(full_map):
    res = full_map
    truth = cogging_torque(PLANT, res.map.theta_centers_rad)
    corr = np.corrcoef(-res.map.values_nm, truth)[0, 1]
    assert corr > 0.99


def test_direction_pairing_identity():
    cw = np.array([1.0, 2.0, 3.0])
    ccw = np.array([-1.0, -2.0, -3.0])
    assert np.allclose(pair_directions(cw, ccw), 0.0)   # friction pair cancels
    assert np.allclose(pair_directions(cw + 5.0, ccw + 5.0), 5.0)


def test_bandlimit_kills_high_orders():
    n = 1440
    th = (np.arange(n) + 0.5) * TWO_PI / n
    sig = 1.0e-3 * np.sin(100 * th) + 0.5e-3 * np.sin(500 * th)
    out = bandlimit(sig, 240)
    spec = np.abs(np.fft.rfft(out))
    assert spec[100] > 0.9 * n / 2 * 1e-3
    assert spec[500] < 1e-12


def test_coverage_counts_match_drag_plan():
    res = _run(revolutions_per_direction=4, skip_revolutions=1)
    # samples/rev at 2 kHz, 0.3 rad/s: ~41900; per bin: /1440 ~ 29; 4 revs->~117
    assert res.min_visits >= 80
    assert res.wall_revolutions == pytest.approx(2 * 4, rel=0.05)


def test_single_pass_is_coarse_two_pass_refines():
    r1 = _run(passes=1)
    r2 = _run(passes=2)
    assert r2.bin_residual_rms_nm < r1.bin_residual_rms_nm * 0.5


def test_result_map_validates_against_plant():
    res = _run(passes=1)
    res.map.validate(PLANT)            # must not raise
    assert res.map.n_bins % PLANT.cogging_periods_per_rev == 0
    assert np.all(np.isfinite(res.map.values_nm))


def test_invalid_calibration_configs_rejected():
    with pytest.raises(ValueError):
        CalibrationConfig(omega_cal_rad_s=0.0)
    with pytest.raises(ValueError):
        CalibrationConfig(skip_revolutions=4, revolutions_per_direction=4)
    with pytest.raises(ValueError):
        CalibrationConfig(passes=3)
    with pytest.raises(ValueError):
        CalibrationConfig(sigma_measurement_nm=-1.0)
    with pytest.raises(ValueError):
        CalibrationConfig(n_bins=0)
