import csv
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from traction.model import (Config, PowerSegment, Train, calculate_vuf_pct, feeder_impedances,
                            phase_currents_from_pair_loads, run, solve_catenary_voltage, solve_feeder)

ROOT = Path(__file__).resolve().parents[1]
ZT, ZC = .05 + .4j, .09 + .24j
STIFF = dict(grid_source_impedance_ohm=0j)


def source(vll=110_000.0):
    return vll / np.sqrt(3) * np.exp(-2j * np.pi * np.array([0, 1, 2]) / 3)


def corridor(*trains, duration=10.0, **changes):
    """Trains given as (position km, power MW[, speed m/s])."""
    made = tuple(Train(f"t{i}", x[0], x[2] if len(x) > 2 else 0.0, 0.0, (PowerSegment(0, duration, x[1]),))
                 for i, x in enumerate(trains))
    return run(Config(duration_s=duration, dt_s=5, trains=made, **changes))


def test_phase_currents_by_hand():
    v = source()
    power = 10e6 + 2e6j
    i = phase_currents_from_pair_loads({"BC": power}, v)
    np.testing.assert_allclose((v[1] - v[2]) * np.conj(i[1]), power)
    assert i[0] == 0 and i[2] == -i[1]
    # Phase powers add up to the load.
    assert np.sum(v * np.conj(i)) == pytest.approx(power)


def test_unbalance_factor_by_hand():
    a = np.exp(2j * np.pi / 3)
    mixed = 100 * np.array([1, a**2, a]) + 3 * np.array([1, a, a**2])
    assert calculate_vuf_pct(mixed) == pytest.approx(3)
    equal = {p: 10e6 + 1e6j for p in ("AB", "BC", "CA")}
    assert calculate_vuf_pct(source() - (.08 + .8j) * phase_currents_from_pair_loads(equal, source())) < 1e-10
    # One pair load: |V2| = |Z I| / sqrt(3).
    current = phase_currents_from_pair_loads({"AB": 15e6}, source())
    loaded = source() - .8j * current
    assert calculate_vuf_pct(loaded) == pytest.approx(100 * .8 * abs(current[0]) / np.sqrt(3) / (110e3 / np.sqrt(3)), rel=.01)


def test_single_train_matches_the_exact_solution():
    # |V| solves |V|^4 + (2(RP + XQ) - Vs^2)|V|^2 + |Z|^2 |S|^2 = 0.
    z = ZT + 7 * ZC
    for p in (8e6, 20e6, -8e6):
        q = abs(p) * np.tan(np.arccos(.95))
        b = 2 * (z.real * p + z.imag * q) - 25e3**2
        exact = np.sqrt((-b + np.sqrt(b * b - 4 * abs(z)**2 * (p * p + q * q))) / 2)
        v, i = solve_catenary_voltage(25_000, p, .95, z)
        assert abs(v) == pytest.approx(exact, rel=1e-8)
        assert v * np.conj(i) == pytest.approx(p + 1j * q)


def test_shared_impedances():
    z = feeder_impedances([-3.0, -5.0, 2.0], ZT, ZC)
    np.testing.assert_allclose(z, ZT + ZC * np.array([[3, 3, 0], [3, 5, 0], [0, 0, 2]]))


def test_trains_on_one_substation_pull_each_other_down():
    alone = corridor((7, 8.0), **STIFF)["pantograph_voltage_v"][0, 0]
    pair = corridor((7, 8.0), (7, 8.0), **STIFF)["pantograph_voltage_v"][0]
    # Two equal trains side by side are one train of twice the power.
    double = corridor((7, 16.0), **STIFF)["pantograph_voltage_v"][0, 0]
    np.testing.assert_allclose(pair, double, rtol=1e-8)
    assert 25_000 - pair[0] > 1.9 * (25_000 - alone)
    # Opposite sides of a substation share only its transformer.
    split = corridor((8, 8.0), (22, 8.0), **STIFF)["pantograph_voltage_v"][0]
    assert split[0] == pytest.approx(split[1])
    assert pair[0] < split[0] < alone
    # A braking train lifts its neighbour.
    assert corridor((7, 8.0), (6, -8.0), **STIFF)["pantograph_voltage_v"][0, 0] > alone


def test_different_substations_do_not_interact_on_a_stiff_grid():
    alone = corridor((7, 8.0), **STIFF)["pantograph_voltage_v"][0, 0]
    assert corridor((7, 8.0), (29, 12.0), **STIFF)["pantograph_voltage_v"][0, 0] == pytest.approx(alone)


def test_power_balances_from_grid_to_trains():
    out = corridor((3, 9.0), (6, 7.0), (17, -4.0), (26, 8.0))
    i = out["phase_current_a"][0]
    from_source = np.sum(source() * np.conj(i))
    grid_loss = np.sum(np.abs(i)**2) * (.08 + .8j)
    stations = out["substation_power_va"][0]
    assert from_source == pytest.approx(stations.sum() + grid_loss, rel=1e-6)
    # Line loss, one side of the first substation: both currents to km 3, one beyond.
    v, amps = solve_feeder(25e3 * abs(np.subtract(*out["phase_voltage_v"][0][:2])) / 110e3, [9e6, 7e6], .95,
                           feeder_impedances([3, 6], ZT, ZC))
    loss = abs(amps.sum())**2 * (ZT + 3 * ZC) + abs(amps[1])**2 * 3 * ZC
    tangent = np.tan(np.arccos(.95))
    assert stations[0] == pytest.approx(16e6 * (1 + 1j * tangent) + loss, rel=1e-6)
    np.testing.assert_allclose(out["phase_voltage_v"][0], source() - (.08 + .8j) * i)
    np.testing.assert_allclose(out["pantograph_sag_pct"], (25e3 - out["pantograph_voltage_v"]) / 250)


def test_two_substations_on_one_phase_pair_add_up():
    out = corridor((3, 9.0), (27, 7.0), substation_positions_km=(0.0, 30.0), substation_phase_pairs=("AB", "AB"))
    v, i = out["phase_voltage_v"][0], out["phase_current_a"][0]
    assert (v[0] - v[1]) * np.conj(i[0]) == pytest.approx(out["substation_power_va"][0].sum(), rel=1e-6)


def test_weak_grid_lowers_train_voltage():
    weak = corridor((7, 8.0), grid_source_impedance_ohm=1 + 20j)["pantograph_voltage_v"][0, 0]
    assert weak < corridor((7, 8.0), **STIFF)["pantograph_voltage_v"][0, 0] - 100


def test_moving_train_changes_substation_and_then_leaves():
    out = corridor((1, 2.0, 100.0), duration=400.0)
    np.testing.assert_allclose(out["train_position_km"][:3, 0], [1.0, 1.5, 2.0])
    station = out["train_substation_index"][:, 0]
    assert list(np.unique(station)) == [0, 1, 2]
    assert out["train_position_km"][np.argmax(station == 1), 0] == pytest.approx(7.5, abs=.51)
    gone = out["time_s"] > 290
    assert np.all(out["train_on_line"][:, 0] == ~gone)
    assert np.all(out["train_power_w"][gone] == 0) and np.all(out["train_power_w"][~gone] == 2e6)
    assert np.isnan(out["pantograph_voltage_v"][gone]).all() and np.isfinite(out["pantograph_voltage_v"][~gone]).all()
    assert np.all(out["substation_power_va"][gone] == 0) and np.all(out["vuf_pct"][gone] < 1e-9)


def test_late_start_and_power_segments():
    train = Train("late", 5, 10, 20, (PowerSegment(0, 30, 4), PowerSegment(30, 80, -2)))
    out = run(Config(duration_s=100, dt_s=10, trains=(train,)))
    np.testing.assert_allclose(out["train_power_w"][:, 0] / 1e6, [0, 0, 4, 4, 4, -2, -2, -2, -2, -2, 0])
    np.testing.assert_allclose(out["train_position_km"][:4, 0], [5, 5, 5, 5.1])


def test_voltage_limits_are_flagged():
    out = corridor((7.4, 60.0), **STIFF)
    assert out["pantograph_voltage_v"][0, 0] < 25_000
    low = corridor((7.4, 40.0), minimum_train_voltage_v=23_000.0)
    assert low["voltage_outside_limits"][:-1].all()
    assert not corridor((7.4, 8.0))["voltage_outside_limits"].any()
    assert corridor((7.4, 0.0), maximum_train_voltage_v=24_000.0)["voltage_outside_limits"].all()


def test_impossible_loads_say_so():
    with pytest.raises(RuntimeError, match="cannot deliver"):
        corridor((7.4, 200.0))


@pytest.mark.parametrize("changes", [
    dict(power_factor=1.1), dict(dt_s=3.0), dict(traction_voltage_v=float("nan")), dict(substation_phase_pairs=("AB", "BC")),
    dict(substation_phase_pairs=("AB", "BC", "XX")), dict(substation_positions_km=(0.0, 15.0, 31.0)), dict(trains=()),
    dict(minimum_train_voltage_v=float("nan")), dict(catenary_loop_impedance_ohm_per_km=complex(-1, 0))])
def test_bad_corridors_are_refused(changes):
    good = Config(duration_s=10, dt_s=5, trains=(Train("a", 1, 0, 0, (PowerSegment(0, 10, 1),)),))
    with pytest.raises(ValueError):
        replace(good, **changes).validate()


@pytest.mark.parametrize("segments", [
    (PowerSegment(0, 4, 1), PowerSegment(5, 10, 0)), (PowerSegment(1, 10, 1),), (PowerSegment(0, 9, 1),),
    (PowerSegment(0, 10, float("nan")),), ()])
def test_bad_schedules_are_refused(segments):
    with pytest.raises(ValueError):
        Config(duration_s=10, dt_s=5, trains=(Train("bad", 1, 0, 0, segments),)).validate()


def test_example_and_its_files(tmp_path):
    subprocess.run([sys.executable, "-m", "traction", "--out", str(tmp_path)], cwd=ROOT, check=True, capture_output=True)
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["trains_leaving_the_line"] == [] and summary["samples_outside_voltage_limits"] == 0
    rows = list(csv.DictReader((tmp_path / "train_loads.csv").read_text().splitlines()))
    assert len(rows) == 3 * 181
    volts = [float(r["pantograph_voltage_kv"]) for r in rows]
    assert min(volts) == pytest.approx(summary["minimum_pantograph_voltage_kv"])
    assert max(volts) == pytest.approx(summary["maximum_pantograph_voltage_kv"])
