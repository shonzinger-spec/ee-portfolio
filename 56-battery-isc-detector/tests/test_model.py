import numpy as np
import pytest

from battery_isc.model import SimulationConfig, generate_synthetic, run_pipeline


def test_injected_isc_is_flagged_within_expected_window():
    cfg = SimulationConfig(duration_hours=36, fault_hour=18, fault_cell=5)
    data = generate_synthetic(cfg)
    out = run_pipeline(data, cfg)
    fault_step = out["alert_step"][cfg.fault_cell]
    assert fault_step >= 0
    assert fault_step * cfg.dt_s / 3600 - cfg.fault_hour < 8.0
    assert cfg.fault_cell in out["summary"]["alerted_cells"]
    assert out["voltage_consensus_drop_v"][fault_step, cfg.fault_cell] >= cfg.isc_voltage_consensus_drop_v


def test_healthy_cells_do_not_alarm_in_seeded_run():
    cfg = SimulationConfig(duration_hours=36, fault_hour=18, fault_cell=5)
    data = generate_synthetic(cfg)
    out = run_pipeline(data, cfg)
    assert all(out["alert_step"][i] == -1 for i in range(cfg.cells) if i != cfg.fault_cell)
    healthy = np.arange(cfg.cells) != cfg.fault_cell
    assert np.mean(np.abs(out["estimated_capacity_ah"][-1, healthy]
                          - data["capacity_truth_ah"][healthy])) < 0.02


def test_no_fault_run_has_no_short_alert():
    cfg = SimulationConfig(duration_hours=24, fault_hour=30, fault_cell=5)
    out = run_pipeline(generate_synthetic(cfg), cfg)
    assert np.all(out["alert_step"] == -1)


def test_telemetry_shape_validation():
    cfg = SimulationConfig(duration_hours=1)
    data = generate_synthetic(cfg)
    data["temperature_c"] = data["temperature_c"][:, :-1]
    with pytest.raises(ValueError):
        run_pipeline(data, cfg)


def test_configuration_rejects_invalid_cell():
    with pytest.raises(ValueError):
        SimulationConfig(fault_cell=12).validate()
