import csv
import json
from dataclasses import replace
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from droop.model import Generator, LoadStep, Microgrid, simulate

ROOT = Path(__file__).resolve().parents[1]
GENS = (Generator('A', 5, 1.5, .05, .02, .2, .3, 0, 12, -4, 6), Generator('B', 5, 1.5, .10, .04, .35, .4, 0, 12, -4, 6))
GRID = Microgrid(GENS, 10, 3, inertia_mw_s_per_hz=12, damping_mw_per_hz=2, q_to_v_pu_per_mvar=.01)
P_REF, Q_REF = np.array([5, 5]), np.array([1.5, 1.5])


def test_active_power_is_shared_by_droop():
    r = simulate(GRID, (LoadStep(1, 4, 0),), 12, .02)
    # 4 MW over 1/0.05 + 1/0.10 + 2 = 32 MW/Hz.
    assert r['frequency_hz'][-1] == pytest.approx(60 - 4 / 32, abs=1e-5)
    np.testing.assert_allclose(r['p_mw'][-1] - P_REF, [2.5, 1.25], atol=1e-4)
    assert r['at_limit'] == [] and r['trip_time_s'] is None


def test_reactive_power_and_voltage_by_hand():
    r = simulate(GRID, (LoadStep(1, 0, 2),), 12, .02)
    # dV = -0.01 * 2 / (1 + 0.01 * (1/0.02 + 1/0.04)); each generator adds -dV over its slope.
    dv = -.02 / 1.75
    assert r['voltage_pu'][-1] == pytest.approx(1 + dv, abs=1e-6)
    np.testing.assert_allclose(r['q_mvar'][-1] - Q_REF, [-dv / .02, -dv / .04], atol=1e-4)


def test_trajectory_obeys_each_equation():
    r = simulate(replace(GRID, inertia_mw_s_per_hz=20), (LoadStep(1, 4, 2),), 4, .001)
    t = r['time_s']
    k = np.flatnonzero(t > 1.0)[5:-5:97]
    slope = lambda x: (x[k + 1] - x[k - 1]) / (t[k + 1] - t[k - 1])
    f, v, p, q = r['frequency_hz'], r['voltage_pu'], r['p_mw'], r['q_mvar']
    np.testing.assert_allclose(slope(f), (p[k].sum(1) - 14 - 2 * (f[k] - 60)) / 20, atol=1e-4)
    np.testing.assert_allclose(slope(v), (1 + .01 * (q[k].sum(1) - 5) - v[k]) / .25, atol=1e-4)
    for i, g in enumerate(GENS):
        np.testing.assert_allclose(slope(p[:, i]), (5 - (f[k] - 60) / g.mp_hz_per_mw - p[k, i]) / g.tau_p_s, atol=1e-3)
        np.testing.assert_allclose(slope(q[:, i]), (1.5 - (v[k] - 1) / g.nq_v_per_mvar - q[k, i]) / g.tau_q_s, atol=1e-3)


def test_balanced_base_stays_steady_and_loads_return():
    base = simulate(GRID, (), 2, .02)
    assert np.max(np.abs(base['frequency_hz'] - 60)) < 1e-9
    r = simulate(GRID, (LoadStep(1, 4, 2), LoadStep(5, -4, -2)), 12, .02)
    assert abs(r['frequency_hz'][-1] - 60) < 1e-4 and abs(r['voltage_pu'][-1] - 1) < 1e-4


def test_load_columns_and_times():
    r = simulate(GRID, (LoadStep(0, 1, .5), LoadStep(1, 2, 1)), 2, .1)
    np.testing.assert_allclose(r['time_s'], np.arange(21) * .1, atol=1e-12)
    assert r['load_p_mw'][0] == 11 and r['load_q_mvar'][0] == 3.5
    k = int(np.argmin(abs(r['time_s'] - 1)))
    assert list(r['load_p_mw'][k - 1:k + 1]) == [11, 13] and r['load_q_mvar'][k] == 4.5


def test_a_full_generator_stops_and_is_named():
    r = simulate(GRID, (LoadStep(1, 13, 0),), 15, .02)
    # B alone carries the rest: 23 - 12 = 11 = 5 - df/0.1 - (-2 df)... df*(10 + 2) = -6.
    assert r['p_mw'][-1, 0] == pytest.approx(12, abs=1e-4)
    assert r['frequency_hz'][-1] == pytest.approx(59.5, abs=1e-4)
    assert r['at_limit'] == ['A active power']
    r = simulate(GRID, (LoadStep(1, 0, 18),), 15, .02)
    assert r['q_mvar'].max() <= 6 + 1e-9 and r['at_limit'] == ['A reactive power']
    r = simulate(GRID, (LoadStep(1, -10, 0),), 15, .02)
    assert r['p_mw'].min() >= -1e-9 and r['at_limit'] == ['A active power']


@pytest.mark.parametrize('step, reason, column, limit', [
    (LoadStep(1, 25, 0), 'underfrequency', 'frequency_hz', 57.0),
    (LoadStep(1, -18, 0), 'overfrequency', 'frequency_hz', 63.0),
    (LoadStep(1, 0, 40), 'undervoltage', 'voltage_pu', .8),
    (LoadStep(1, 0, -40), 'overvoltage', 'voltage_pu', 1.2)])
def test_overload_trips_the_bus(step, reason, column, limit):
    r = simulate(GRID, (step, LoadStep(20, 1, 0)), 30, .02)
    assert r['trip_reason'] == reason and 1 < r['trip_time_s'] < 20
    before, after = r['time_s'] < r['trip_time_s'], r['time_s'] > r['trip_time_s']
    worst = r[column][before]
    assert (worst.min() if limit < 60 and reason.startswith('under') else worst.max()) == pytest.approx(limit, abs=.05)
    for name in ('frequency_hz', 'voltage_pu', 'p_mw', 'q_mvar'):
        assert np.all(r[name][after] == 0)
    assert len(r['time_s']) == len(r['load_p_mw']) == 1501


@pytest.fixture
def no_solver(monkeypatch):
    """Bad input must be refused first: with a missing number the solver never returns."""
    monkeypatch.setattr('droop.model.solve_ivp', lambda *a, **k: pytest.fail('bad input reached the solver'))


@pytest.mark.parametrize('grid', [
    replace(GRID, base_load_mw=9), replace(GRID, base_load_mvar=2), replace(GRID, trip_low_hz=61), replace(GRID, generators=()),
    replace(GRID, generators=(GENS[0], GENS[0])), replace(GRID, inertia_mw_s_per_hz=0),
    replace(GRID, generators=(replace(GENS[0], p_max_mw=4), GENS[1]))])
def test_inconsistent_systems_are_refused(grid, no_solver):
    with pytest.raises(ValueError):
        simulate(grid, (), 2, .1)


@pytest.mark.parametrize('name', ['base_load_mw', 'inertia_mw_s_per_hz', 'damping_mw_per_hz'])
def test_missing_settings_are_refused(name, no_solver):
    with pytest.raises(ValueError, match='finite'):
        simulate(replace(GRID, **{name: float('nan')}), (), 2, .1)
    with pytest.raises(ValueError, match='finite'):
        replace(GENS[0], p_max_mw=float('nan')).validate()


@pytest.mark.parametrize('steps, duration', [
    ((LoadStep(8, 1, 0),), 8), ((LoadStep(-1, 1, 0),), 8), ((LoadStep(1, 1, 0), LoadStep(1, 2, 0)), 8),
    ((LoadStep(1, float('nan'), 0),), 8), ((), 0), ((), float('nan'))])
def test_bad_runs_are_refused(steps, duration, no_solver):
    with pytest.raises(ValueError):
        simulate(GRID, steps, duration, .1)


def test_command_line_reports_a_trip(tmp_path):
    case = json.loads((ROOT / 'examples/islanded.json').read_text())
    case['load_steps'][0]['delta_p_mw'] = 30
    (tmp_path / 'case.json').write_text(json.dumps(case))
    subprocess.run([sys.executable, '-m', 'droop', '--input', str(tmp_path / 'case.json'), '--output', str(tmp_path)],
                   cwd=ROOT, check=True, capture_output=True)
    summary = json.loads((tmp_path / 'summary.json').read_text())
    assert summary['trip_reason'] == 'underfrequency' and summary['frequency_final_hz'] == 0
    assert summary['frequency_nadir_hz'] == pytest.approx(57, abs=.05)
    rows = list(csv.DictReader((tmp_path / 'timeseries.csv').read_text().splitlines()))
    assert len(rows) == summary['samples'] and float(rows[-1]['p_VSG_A_mw']) == 0
