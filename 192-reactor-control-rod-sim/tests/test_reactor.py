from __future__ import annotations

import json
from dataclasses import replace

import numpy as np
import pytest

from reactor import (
    ReactorConfig,
    equilibrium_precursors,
    kinetics_rhs,
    linearized_lqi_gain,
    run_experiment,
    simulate,
    target_state,
    validate,
    write_outputs,
)


def short_config() -> ReactorConfig:
    return replace(ReactorConfig(), duration_s=12.0, load_rejection_time_s=2.0)


def test_six_group_equilibrium_is_critical_and_precursors_balance() -> None:
    cfg = ReactorConfig()
    state = np.concatenate(([1.0], equilibrium_precursors(cfg), [0.0, 0.0]))
    derivative = kinetics_rhs(0.0, state, cfg, rod_position_pu=0.0)
    assert cfg.beta == pytest.approx(0.0065)
    assert np.max(np.abs(derivative)) < 1e-10
    assert equilibrium_precursors(cfg).shape == (6,)


def test_lqi_gain_and_target_equilibrium_are_finite_and_within_travel() -> None:
    cfg = ReactorConfig()
    gain = linearized_lqi_gain(cfg)
    target = target_state(cfg.target_power_after_rejection_pu, 0.0, cfg)
    assert gain.shape == (1, 11)
    assert np.all(np.isfinite(gain))
    assert np.all(np.isfinite(target))
    assert cfg.rod_min_pu <= target[-1] <= cfg.rod_max_pu


def test_controller_tracks_step_with_rate_and_travel_limited_stepper() -> None:
    cfg = short_config()
    rows, summary = simulate(cfg, controller_enabled=True)
    controlled = summary
    position = np.asarray([row["rod_position_pu"] for row in rows])
    power = np.asarray([row["neutron_flux_pu"] for row in rows])
    target = np.asarray([row["target_power_pu"] for row in rows])
    assert np.all(np.isfinite(power))
    assert controlled["settling_time_after_event_s"] is not None
    assert controlled["settling_time_after_event_s"] <= 8.0
    assert np.max(np.abs(np.diff(position))) <= cfg.rod_rate_limit_pu_s * cfg.control_period_s + 1e-12
    assert np.max(position) <= cfg.rod_max_pu
    assert np.min(position) >= cfg.rod_min_pu
    assert np.allclose(position / cfg.rod_step_pu, np.round(position / cfg.rod_step_pu), atol=1e-8)
    assert np.max(np.abs(power[target < 1.0][-20:] - target[target < 1.0][-20:])) < 0.02
    repeated, _ = simulate(cfg, controller_enabled=True)
    assert np.allclose(power, [row["neutron_flux_pu"] for row in repeated], rtol=1e-9, atol=1e-10)


def test_controller_improves_final_tracking_vs_rod_held_case(tmp_path) -> None:
    cfg = short_config()
    rows, result = run_experiment(cfg)
    controlled_error = abs(rows[-1]["neutron_flux_pu"] - rows[-1]["target_power_pu"])
    hold_error = result["rod_held_comparison"]["max_abs_tracking_error_after_event_pu"]
    assert controlled_error < 0.01
    assert controlled_error < hold_error
    out = tmp_path / "artifacts"
    write_outputs(out, rows, result)
    assert (out / "transient.csv").exists()
    assert (out / "control_transient.svg").exists()
    assert json.loads((out / "summary.json").read_text())["controlled"]["settling_time_after_event_s"] is not None


def test_validation_rejects_nonphysical_setup() -> None:
    with pytest.raises(ValueError, match="six delayed-neutron groups"):
        validate(replace(ReactorConfig(), beta_groups=(0.0065,)))
    with pytest.raises(ValueError, match="rod travel"):
        validate(replace(ReactorConfig(), rod_min_pu=0.0))
    with pytest.raises(ValueError, match="post-event target"):
        validate(replace(ReactorConfig(), target_power_after_rejection_pu=1.0))
    with pytest.raises(ValueError, match="permit at least one actuator step"):
        validate(replace(ReactorConfig(), rod_rate_limit_pu_s=0.01))
    with pytest.raises(ValueError, match="finite"):
        validate(replace(ReactorConfig(), fuel_feedback_per_k=float("nan")))
