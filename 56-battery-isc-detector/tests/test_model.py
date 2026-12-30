from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import numpy as np
import pytest

from battery_isc.model import SimulationConfig, _measurement_update, _predict, generate_synthetic, run_pipeline

SEEDS = range(8)
NO_FAULT = 999.0


def latency_h(cfg, out, cell=None):
    step = out["alert_step"][cfg.fault_cell if cell is None else cell]
    return None if step < 0 else out["time_s"][step] / 3600 - cfg.fault_hour


def _seed_run(job):
    seed, fault_hour = job
    cfg = SimulationConfig(seed=seed, duration_hours=26, fault_hour=fault_hour)
    data = generate_synthetic(cfg)
    out = run_pipeline(data, cfg)
    healthy = np.arange(cfg.cells) != cfg.fault_cell
    if fault_hour == NO_FAULT:
        healthy[:] = True
    capacity_error = np.mean(np.abs(out["estimated_capacity_ah"][-1] - data["capacity_truth_ah"])[healthy])
    first = out["alert_step"][cfg.fault_cell]
    loss = (np.min(out["voltage_consensus_drop_v"][first - 4:first + 1, cfg.fault_cell]) if first >= 0 else None)
    return latency_h(cfg, out), int(np.count_nonzero(out["alert_step"][healthy] >= 0)), capacity_error, loss


@pytest.fixture(scope="module")
def seed_runs():
    jobs = [(seed, hour) for hour in (18.0, NO_FAULT) for seed in SEEDS]
    with ProcessPoolExecutor() as pool:
        return dict(zip(jobs, pool.map(_seed_run, jobs)))


@lru_cache(maxsize=None)
def short_case():
    """A stronger short, 2 h into a 6 h record."""
    cfg = SimulationConfig(duration_hours=6, fault_hour=2, fault_resistance_ohm=20)
    return cfg, generate_synthetic(cfg)


def run_short(edit=lambda data: None):
    cfg, data = short_case()
    data = {key: value.copy() if isinstance(value, np.ndarray) else value for key, value in data.items()}
    edit(data)
    return cfg, run_pipeline(data, cfg)


def test_detection_time_is_consistent_across_batteries(seed_runs):
    latencies = [seed_runs[seed, 18.0][0] for seed in SEEDS]
    assert None not in latencies
    assert 1.0 < min(latencies) and max(latencies) < 4.0


def test_every_alarm_is_backed_by_five_samples_of_voltage_loss(seed_runs):
    assert all(seed_runs[seed, 18.0][3] >= SimulationConfig().isc_voltage_consensus_drop_v for seed in SEEDS)


def test_no_false_alarms_across_batteries(seed_runs):
    assert all(result[1] == 0 for result in seed_runs.values())


def test_capacity_estimates(seed_runs):
    assert all(result[2] < 0.04 for result in seed_runs.values())


def test_alarm_needs_consecutive_samples_and_then_latches():
    cfg, out = run_short()
    first = out["alert_step"][cfg.fault_cell]
    assert first > 0
    over = ((out["voltage_consensus_drop_v"][:, cfg.fault_cell] >= cfg.isc_voltage_consensus_drop_v)
            & (1 / out["estimated_self_discharge_resistance_ohm"][:, cfg.fault_cell] >= cfg.isc_conductance_alarm_s))
    assert np.all(over[first - 4:first + 1])
    assert not np.any(np.convolve(over[:first], np.ones(5), "valid") == 5)
    assert np.all(out["alarms"][first:, cfg.fault_cell])


def test_alarm_stays_on_when_the_short_goes_away():
    def reconnect(data):
        data["voltage_v"][240:, 5] = data["voltage_v"][240:, 4]
    cfg, out = run_short(reconnect)
    assert 120 < out["alert_step"][5] < 240
    assert out["alarms"][-1, 5]


@pytest.mark.parametrize("fault_hour", [0.0, 2.0, 5.0])
def test_short_early_in_the_record_is_not_explained_away_as_low_capacity(fault_hour):
    cfg = SimulationConfig(duration_hours=fault_hour + 4, fault_hour=fault_hour)
    assert latency_h(cfg, run_pipeline(generate_synthetic(cfg), cfg)) < 3.0


def test_leak_shared_by_all_cells_is_not_blamed_on_one():
    """A current-sensor offset looks like the same leak in every cell."""
    cfg = SimulationConfig(duration_hours=26, fault_hour=NO_FAULT)
    data = generate_synthetic(cfg)
    data["current_a"] = data["current_a"] - 0.02
    out = run_pipeline(data, cfg)
    assert np.median(out["estimated_self_discharge_resistance_ohm"][-1]) < 1 / cfg.isc_conductance_alarm_s
    assert np.all(out["alert_step"] == -1)


@pytest.mark.parametrize("name", ["voltage_v", "temperature_c"])
def test_one_missing_reading_does_not_stop_detection(name):
    def drop(data):
        data[name][60, 5] = np.nan
    cfg, reference = run_short()
    cfg, out = run_short(drop)
    assert np.isfinite(out["state"]).all()
    assert abs(out["alert_step"][5] - reference["alert_step"][5]) <= 5
    assert out["summary"]["voltage_sensor_fault_cells"] == []


def test_missing_reading_pauses_the_alarm_count():
    cfg, reference = run_short()
    first = reference["alert_step"][5]

    def drop(data):
        data["voltage_v"][first - 1, 5] = np.nan
    assert run_short(drop)[1]["alert_step"][5] == first + 1


def test_first_reading_missing():
    def drop(data):
        data["voltage_v"][0, 5] = np.nan
        data["temperature_c"][0, 5] = np.nan
    cfg, out = run_short(drop)
    assert np.isfinite(out["state"]).all() and out["alert_step"][5] > 0


@pytest.mark.parametrize("value", ["frozen", np.nan, 0.0, 9.9])
def test_failed_voltage_sensor_is_reported_and_not_called_a_short(value):
    cfg = SimulationConfig(duration_hours=10, fault_hour=NO_FAULT)
    data = generate_synthetic(cfg)
    data["voltage_v"][240:, 7] = data["voltage_v"][240, 7] if value == "frozen" else value
    out = run_pipeline(data, cfg)
    assert np.all(out["alert_step"] == -1)
    assert out["summary"]["voltage_sensor_fault_cells"] == [7]
    first = np.flatnonzero(out["voltage_sensor_fault"][:, 7])[0]
    assert first == (250 if value == "frozen" else 249)
    assert not out["voltage_sensor_fault"][:, np.arange(cfg.cells) != 7].any()


def test_failed_temperature_sensor_is_reported():
    def fail(data):
        data["temperature_c"][60:, 5] = np.nan
    cfg, out = run_short(fail)
    assert out["summary"]["temperature_sensor_fault_cells"] == [5]
    assert out["alert_step"][5] > 0, "voltage alone still finds the short"


def test_gap_in_the_record_does_not_cause_an_alarm():
    cfg = SimulationConfig(duration_hours=12, fault_hour=NO_FAULT)
    data = generate_synthetic(cfg)
    keep = np.r_[0:302, 420:len(data["time_s"])]  # the gap starts just after a current pulse
    for key in ("time_s", "current_a", "voltage_v", "temperature_c"):
        data[key] = data[key][keep]
    out = run_pipeline(data, cfg)
    assert np.isfinite(out["state"]).all()
    assert np.all(np.abs(out["state"][:, :, 4]) < 0.03), "polarization stays physical across the gap"
    assert np.all(out["alert_step"] == -1)


def test_jacobian_matches_finite_differences():
    cfg = SimulationConfig()
    x = np.array([0.6, 6.1, 1 / 90.0, 26.0, 0.004])
    _, with_unit = _predict(x, np.eye(5), 3.0, 60.0, cfg)
    _, noise = _predict(x, np.zeros((5, 5)), 3.0, 60.0, cfg)
    step = np.array([1e-5, 1e-4, 1e-6, 1e-3, 1e-6])
    F = np.column_stack([(_predict(x + d, np.eye(5), 3.0, 60.0, cfg)[0]
                          - _predict(x - d, np.eye(5), 3.0, 60.0, cfg)[0]) / (2 * d.sum())
                         for d in np.diag(step)])
    difference = np.abs(F @ F.T - (with_unit - noise))
    assert np.all(difference <= 1e-6 + 0.02 * np.abs(F @ F.T))


def test_update_without_readings_changes_nothing():
    cfg = SimulationConfig()
    x, P = np.array([0.6, 6.0, 1e-4, 25.0, 0.0]), np.eye(5) * 1e-4
    out_x, out_P, innovation = _measurement_update(x, P, np.array([np.nan, np.nan]), 0.0, cfg)
    assert np.array_equal(out_x, x) and np.array_equal(out_P, P) and np.isnan(innovation).all()


def test_bad_telemetry_rejected():
    cfg = SimulationConfig(duration_hours=1)
    for key, edit in (("temperature_c", lambda a: a[:, :-1]), ("time_s", lambda a: a[::-1]),
                      ("current_a", lambda a: np.where(np.arange(len(a)) == 3, np.nan, a))):
        data = generate_synthetic(cfg)
        data[key] = edit(data[key])
        with pytest.raises(ValueError):
            run_pipeline(data, cfg)


@pytest.mark.parametrize("bad", [dict(fault_cell=12), dict(cells=1), dict(consecutive_samples=0),
                                 dict(sensor_fault_samples=1), dict(capacity_lag_h=0.0)])
def test_configuration_rejected(bad):
    with pytest.raises(ValueError):
        SimulationConfig(**bad).validate()
