"""Velocity servo: tracking, saturation, anti-windup, FF equivalence."""

import numpy as np
import pytest

from servo_cogging import (CompensationMap, DriveConfig, PlantConfig,
                           VelocityServo, steady_sweep)
from servo_cogging.drive import ANTI_WINDUP

PLANT = PlantConfig()
DRIVE = DriveConfig()


def _zero_map():
    m = CompensationMap.zeros(1440)
    return m


def test_tracks_constant_velocity_with_zero_steady_error():
    s = VelocityServo(PLANT, DRIVE, map_=None, feedforward=False)
    rec = s.run(steady_sweep(3.0, 1.0, DRIVE.ts_s))
    tail = slice(int(0.5 / DRIVE.ts_s), None)
    assert abs(float(np.mean(rec["omega_rad_s"][tail])) - 3.0) < 5e-3
    # no FF here: the open-loop cogging ripple at 3 rad/s is ~36 mrad/s
    assert float(np.std(rec["omega_rad_s"][tail])) < 0.06


def test_torque_never_exceeds_ceiling_under_violent_step():
    s = VelocityServo(PLANT, DRIVE, map_=_zero_map(), feedforward=True)
    rec = s.run(steady_sweep(100.0, 0.5, DRIVE.ts_s))
    assert float(np.max(np.abs(rec["torque_cmd_nm"]))) <= PLANT.torque_limit_nm + 1e-12
    assert bool(rec["saturated"].any())            # the step does saturate
    # anti-windup keeps the overshoot small (M7 removes it: ~100 rad/s)
    assert float(np.max(rec["omega_rad_s"])) - 100.0 <= 10.0


def test_integral_stays_clamped():
    s = VelocityServo(PLANT, DRIVE, map_=_zero_map(), feedforward=True)
    s.run(steady_sweep(100.0, 0.3, DRIVE.ts_s))
    assert abs(s.integral_nm) <= DRIVE.integral_limit_nm + 1e-12


def test_anti_windup_freeze_prevents_runaway(monkeypatch):
    """Anti-windup = conditional freeze AND integral clamp together; with
    both disabled the same violent step winds up and overshoots wildly."""
    s_ok = VelocityServo(PLANT, DRIVE, map_=_zero_map(), feedforward=True)
    rec_ok = s_ok.run(steady_sweep(100.0, 0.5, DRIVE.ts_s))
    monkeypatch.setattr("servo_cogging.drive.ANTI_WINDUP", False)
    assert ANTI_WINDUP is True                     # module flag restored on exit
    loose = DriveConfig(integral_limit_nm=50.0)    # clamp disabled too
    s_bad = VelocityServo(PLANT, loose, map_=_zero_map(), feedforward=True)
    rec_bad = s_bad.run(steady_sweep(100.0, 0.5, DRIVE.ts_s))
    assert float(np.max(rec_bad["omega_rad_s"])) > float(np.max(rec_ok["omega_rad_s"])) + 20.0


def test_ff_disabled_equals_map_free_bitwise():
    ref = steady_sweep(2.0, 0.5, DRIVE.ts_s)
    a = VelocityServo(PLANT, DRIVE, map_=_zero_map(), feedforward=False).run(ref)
    b = VelocityServo(PLANT, DRIVE, map_=None, feedforward=False).run(ref)
    for k in a:
        assert np.array_equal(a[k], b[k])


def test_velocity_feedback_uses_quantized_encoder():
    """The measured velocity is the quantized-angle difference: its LSB is
    2*pi/2^20 / window."""
    s = VelocityServo(PLANT, DRIVE, map_=None, feedforward=False)
    lsb_v = 2 * np.pi / PLANT.encoder_counts_per_rev / DRIVE.velocity_window_s
    s.run(steady_sweep(2.0, 0.2, DRIVE.ts_s))
    # run one more step and check the reported measurement granularity
    _t, _w, _tc, _tff, w_meas, _te, _sat = s.step(2.0)
    assert (w_meas / lsb_v) == pytest.approx(round(w_meas / lsb_v), abs=1e-6)


def test_invalid_drive_configs_rejected():
    with pytest.raises(ValueError):
        DriveConfig(ts_s=0.0)
    with pytest.raises(ValueError):
        DriveConfig(kp_nm_s_per_rad=-0.1)
    with pytest.raises(ValueError):
        DriveConfig(velocity_window_s=1e-5)        # < ts_s
    with pytest.raises(ValueError):
        DriveConfig(integral_limit_nm=0.0)
