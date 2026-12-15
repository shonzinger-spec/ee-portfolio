import numpy as np
import pytest

from haptics.simulation import Config, DelayLine, run, wave_transform


@pytest.mark.parametrize("force,velocity", [(4.0, 0.2), (-3.0, 0.0), (0.0, -0.7), (-5.0, 0.4)])
def test_wave_transform_preserves_port_power(force, velocity):
    impedance = 13.0
    incoming, outgoing = wave_transform(force, velocity, impedance)
    assert (incoming**2 - outgoing**2) / 2 == pytest.approx(force * velocity, abs=1e-12)


def test_delay_line_exact_sample_count_and_zero_delay():
    line = DelayLine(3)
    assert [line.transmit(x) for x in (1, 2, 3, 4)] == [0, 0, 0, 1]
    direct = DelayLine(0)
    assert direct.transmit(2.5) == 2.5


@pytest.mark.parametrize("delay,stiffness", [(0.01, 100.0), (0.02, 100.0),
                                               (0.08, 450.0), (0.15, 900.0)])
def test_wave_channel_stays_finite_and_energy_balance_is_bounded(delay, stiffness):
    result = run(Config(duration=2.5, dt=0.0005, delay_s=delay,
                       wall_stiffness=stiffness), "wave")
    summary = result["summary"]
    assert summary["finite"]
    assert np.isfinite(result["energy_residual"]).all()
    assert summary["peak_master_position_m"] < 2.0
    assert summary["peak_slave_position_m"] < 2.0
    # Semi-implicit Euler causes a small integration residual; this is a model
    # accounting guard, not a claim of exact discrete-time passivity.
    assert summary["max_abs_energy_residual_j"] < 0.01
    assert summary["final_channel_energy_j"] >= 0


def test_direct_comparator_runs_and_is_explicitly_separate():
    result = run(Config(duration=0.4, dt=0.001), "direct")
    assert result["summary"]["finite"]
    assert result["summary"]["mode"] == "direct"
    assert result["summary"]["energy_balance_applicable"] is False
    assert result["summary"]["max_abs_energy_residual_j"] is None


def test_invalid_parameters_are_rejected():
    with pytest.raises(ValueError):
        run(Config(b=0.0))
    with pytest.raises(ValueError):
        wave_transform(1.0, 1.0, -1.0)
    with pytest.raises(ValueError, match="at least 10 ms"):
        run(Config(delay_s=0.001), "wave")
