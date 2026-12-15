import numpy as np
import pytest

from wsp.model import Config, Surface, adhesion_coefficient, compare, run


def small_config(**changes):
    values = dict(duration_s=4.0, surfaces=(Surface("dry", 0, 2, .32, .018),
                                            Surface("ice", 2, 4, .045, .075)))
    values.update(changes)
    return Config(**values)


def test_adhesion_curve_has_declared_single_peak():
    s = Surface("dry", 0, 1, .3, .02)
    assert adhesion_coefficient(.02, s) == pytest.approx(.3)
    assert adhesion_coefficient(.01, s) < .3
    assert adhesion_coefficient(.2, s) < .3


def test_invalid_surface_schedule_is_rejected():
    c = small_config(surfaces=(Surface("a", 0, 1, .3, .02), Surface("b", 1.1, 4, .1, .04)))
    with pytest.raises(ValueError):
        c.validate()


def test_sensor_quantization_and_filter_are_in_feedback_path():
    c = small_config(duration_s=1.0, surfaces=(Surface("dry", 0, 1, .32, .018),))
    out = run(c, controlled=True)
    res = c.sensor_resolution_m_s
    raw_quantized = np.round(out.vehicle_speed_m_s / res) * res
    assert np.max(np.abs(out.measured_vehicle_speed_m_s - raw_quantized)) > 1e-4
    assert np.max(np.abs(out.vehicle_speed_m_s - out.measured_vehicle_speed_m_s)) > 0
    assert np.isfinite(out.measured_wheel_rim_speed_m_s).all()


def test_torque_cap_reduces_slip_and_activates_in_ice():
    c = small_config()
    fixed = run(c, controlled=False)
    controlled = run(c, controlled=True)
    result = compare(c, fixed, controlled)
    assert result["overall_peak_slip_controlled"] < result["overall_peak_slip_fixed"]
    assert result["surface_metrics_controlled"]["ice"]["peak_slip_ratio"] < result["surface_metrics_fixed_torque"]["ice"]["peak_slip_ratio"]
    assert result["torque_cap_active_samples"] > 0
    assert np.isfinite(controlled.vehicle_speed_m_s).all()
    assert np.all(controlled.applied_torque_nm <= c.requested_torque_nm + 1e-9)


def test_full_surface_profile_is_deterministic_and_finite():
    c = Config()
    a = run(c, controlled=True)
    b = run(c, controlled=True)
    assert np.array_equal(a.slip_ratio, b.slip_ratio)
    assert np.isfinite(a.wheel_speed_rad_s).all()
    assert set(a.surface) == {"dry", "wet", "leaf", "ice"}
