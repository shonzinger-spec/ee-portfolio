import numpy as np
import pytest

from motornvh.model import MotorConfig, compare, simulate


def test_feedforward_reduces_both_ordered_torque_ripple():
    result = compare()
    base, comp = result["metrics"]["baseline"], result["metrics"]["compensated"]
    assert comp["torque_ripple_reduction_pct"] > 80.0
    assert comp["torque_harmonic_6_nm"] < base["torque_harmonic_6_nm"]
    assert comp["torque_harmonic_12_nm"] < base["torque_harmonic_12_nm"]


def test_mount_vibration_proxy_falls_and_current_stays_bounded():
    out = compare()
    metrics = out["metrics"]["compensated"]
    assert metrics["vibration_proxy_reduction_pct"] > 50.0
    assert metrics["peak_total_q_current_a"] <= MotorConfig().q_current_limit_a + 1e-9
    assert np.all(np.isfinite(out["compensated"]["mount_acceleration_m_s2"]))


def test_baseline_has_no_injected_harmonic_current():
    base = simulate(feedforward=False)
    assert np.all(base["injection_6_a"] == 0)
    assert np.all(base["injection_12_a"] == 0)


def test_invalid_sample_rate_rejected():
    with pytest.raises(ValueError):
        MotorConfig(sample_rate_hz=100).validate()
