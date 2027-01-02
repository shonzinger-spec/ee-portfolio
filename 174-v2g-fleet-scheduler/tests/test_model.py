import csv
import json
import subprocess
import sys
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest
from scipy.optimize import linprog

from v2g.examples import load, synthetic_fleet, synthetic_prices
from v2g.model import Config, Fleet, charge_at_once, compare, optimize_fleet

ROOT = Path(__file__).resolve().parents[1]


def fleet(**change):
    base = dict(capacity_kwh=[50, 60], initial_soc=[.3, .4], target_soc=[.75, .8], arrival_hour=[0, 1], departure_hour=[8, 8], charge_limit_kw=[7, 7],
                discharge_limit_kw=[5, 5], throughput_limit_kwh=[40, 45])
    return Fleet(**{**base, **change})


def one(**change):
    return fleet(**{**dict(capacity_kwh=[50], initial_soc=[.5], target_soc=[.5], arrival_hour=[0], departure_hour=[2], charge_limit_kw=[10], discharge_limit_kw=[5], throughput_limit_kwh=[1000]), **change})


def slow_reference(prices, f, c):
    """The same problem written out line by line, with stored energy as extra variables."""
    n, t, dt = f.count, len(prices), c.dt_hours
    def at(kind, i, k):
        return (kind * n * t) + i * t + k
    size, cost, bounds, eq, be, ub, bu = 3 * n * t, np.zeros(3 * n * t), [None] * (3 * n * t), [], [], [], []
    for i in range(n):
        for k in range(t):
            here = f.arrival_hour[i] <= k * dt + 1e-9 and (k + 1) * dt <= f.departure_hour[i] + 1e-9
            bounds[at(0, i, k)], bounds[at(1, i, k)] = (0, f.charge_limit_kw[i] * here), (0, f.discharge_limit_kw[i] * here)
            bounds[at(2, i, k)] = (c.min_soc * f.capacity_kwh[i], c.max_soc * f.capacity_kwh[i])
            cost[at(0, i, k)], cost[at(1, i, k)] = dt * (prices[k] + c.wear_cost_per_kwh), dt * (c.wear_cost_per_kwh - prices[k])
            row = np.zeros(size)
            row[at(2, i, k)], row[at(0, i, k)], row[at(1, i, k)] = 1, -dt * c.charge_efficiency, dt / c.discharge_efficiency
            if k:
                row[at(2, i, k - 1)] = -1
            eq.append(row)
            be.append(0 if k else f.initial_soc[i] * f.capacity_kwh[i])
        row = np.zeros(size)
        row[at(2, i, t - 1)] = -1
        ub.append(row)
        bu.append(-f.target_soc[i] * f.capacity_kwh[i])
        row = np.zeros(size)
        row[at(0, i, 0):at(0, i, t - 1) + 1] = row[at(1, i, 0):at(1, i, t - 1) + 1] = dt
        ub.append(row)
        bu.append(f.throughput_limit_kwh[i])
    for kind, limit in ((0, c.import_limit_kw), (1, c.export_limit_kw)):
        for k in range(t):
            row = np.zeros(size)
            row[[at(kind, i, k) for i in range(n)]] = 1
            ub.append(row)
            bu.append(limit)
    return linprog(cost, A_ub=np.array(ub), b_ub=bu, A_eq=np.array(eq), b_eq=be, bounds=bounds, method="highs")


def test_buy_low_sell_high_by_hand():
    c = Config(wear_cost_per_kwh=.01, charge_efficiency=.9, discharge_efficiency=.8)
    r = optimize_fleet([.05, .30], one(), c)
    # Selling 5 kWh takes 6.25 kWh from the battery, which takes 6.944 kWh from the grid.
    assert r["charge_kw"][0] == pytest.approx([6.25 / .9, 0]) and r["discharge_kw"][0] == pytest.approx([0, 5])
    assert r["energy_bought_cost"] == pytest.approx(.05 * 6.25 / .9) and r["energy_sold_income"] == pytest.approx(1.5)
    assert r["wear_cost"] == pytest.approx(.01 * (5 + 6.25 / .9)) and r["total_cost"] == pytest.approx(r["energy_bought_cost"] - 1.5 + r["wear_cost"])
    assert r["energy_kwh"][0] == pytest.approx([25, 31.25, 25])
    # Worth it only while the sale covers losses and wear: 5*p = (.05+.01)*6.944 + .01*5
    edge = (.06 * 6.25 / .9 + .05) / 5
    assert optimize_fleet([.05, edge - .001], one(), c)["throughput_kwh"] == pytest.approx(0, abs=1e-9) and optimize_fleet([.05, edge + .001], one(), c)["throughput_kwh"] > 11


@pytest.mark.parametrize("seed", range(12))
def test_against_the_problem_written_out_line_by_line(seed):
    rng = np.random.default_rng(seed)
    n, t, dt = 4, 10, rng.choice([.5, 1.0])
    arrival = rng.integers(0, 4, n) * dt
    f = Fleet(rng.uniform(20, 60, n), rng.uniform(.2, .6, n), rng.uniform(.3, .7, n), arrival, arrival + rng.integers(3, 7, n) * dt, rng.uniform(4, 11, n), rng.uniform(3, 9, n), rng.uniform(15, 60, n))
    c = Config(dt_hours=float(dt), charge_efficiency=.9, discharge_efficiency=.85, wear_cost_per_kwh=.01, import_limit_kw=18.0, export_limit_kw=6.0, min_soc=.15, max_soc=.75)
    prices = rng.uniform(0, .5, t)
    reference, got = slow_reference(prices, f, c), optimize_fleet(prices, f, c)
    assert (got is None) == (reference.status == 2)
    if got:
        assert got["total_cost"] == pytest.approx(reference.fun, abs=1e-7)
        share = got["energy_kwh"] / f.capacity_kwh[:, None]
        assert share.min() >= .15 - 1e-7 and share.max() <= .75 + 1e-7 and np.all(share[:, -1] >= f.target_soc - 1e-7)
        assert got["grid_import_kw"].max() <= 18 + 1e-6 and got["grid_export_kw"].max() <= 6 + 1e-6


def test_charge_at_once_by_hand():
    c = Config(charge_efficiency=.9, import_limit_kw=10.0)
    f = fleet(target_soc=[.48, .55], departure_hour=[8, 6])  # 10 kWh each from the grid
    r = charge_at_once(np.full(8, .05), f, c)
    assert r["charge_kw"][0] == pytest.approx([7, 3, 0, 0, 0, 0, 0, 0]) and r["charge_kw"][1] == pytest.approx([0, 7, 3, 0, 0, 0, 0, 0])
    assert r["targets_met"].all() and r["energy_kwh"][:, -1] == pytest.approx([24, 33]) and r["total_cost"] == pytest.approx(20 * .06)
    tight = charge_at_once(np.full(8, .05), f, replace(c, import_limit_kw=5.0))
    assert tight["charge_kw"][1] == pytest.approx([0, 5, 5, 0, 0, 0, 0, 0]) and tight["charge_kw"][0] == pytest.approx([5, 0, 0, 5, 0, 0, 0, 0])
    assert list(charge_at_once(np.full(8, .05), f, replace(c, import_limit_kw=1.5))["targets_met"]) == [False, False]
    assert list(charge_at_once(np.full(8, .05), fleet(target_soc=[.48, .55], throughput_limit_kwh=[9, 45]), c)["targets_met"]) == [False, True]


def test_half_hours():
    prices, f, c = synthetic_prices(), synthetic_fleet(60), Config(import_limit_kw=150.0, export_limit_kw=60.0)
    hour, half = (optimize_fleet(p, f, k) for p, k in ((prices, c), (np.repeat(prices, 2), replace(c, dt_hours=.5))))
    assert half["total_cost"] == pytest.approx(hour["total_cost"], rel=1e-6)
    assert charge_at_once(np.repeat(prices, 2), f, replace(c, dt_hours=.5))["throughput_kwh"] == pytest.approx(charge_at_once(prices, f, c)["throughput_kwh"])


def test_demo_comparison():
    prices, f, c = load(ROOT / "examples/demo.json")
    cases = compare(prices, f, c)
    cost = {name: r["total_cost"] for name, r in cases.items()}
    assert list(cost.values()) == pytest.approx([1858.29, 1703.75, 1645.51, 1749.90], abs=.01)
    assert cases["charge at once"]["grid_import_kw"].max() == pytest.approx(1676, abs=.01) == cases["feed the grid, no higher peak"]["grid_import_kw"].max()
    assert cases["charge at the best hours"]["grid_export_kw"].max() == 0 and all(r["targets_met"].all() for r in cases.values())
    both = cases["also feed the grid"]
    assert np.minimum(both["charge_kw"], both["discharge_kw"]).max() < 1e-6  # no car charges and discharges at once


def test_impossible_request():
    f = fleet(arrival_hour=[7, 1])
    assert optimize_fleet(np.full(8, .05), f) is None and list(charge_at_once(np.full(8, .05), f)["targets_met"]) == [False, True]


def test_bad_input_is_refused():
    for f in fields(Fleet):
        for bad in ([np.nan, 1], [-1, 1], [1]):
            with pytest.raises(ValueError):
                fleet(**{f.name: bad})
    with pytest.raises(ValueError, match="leave"):
        fleet(departure_hour=[0, 8])
    for f in fields(Config):
        for bad in (np.nan, -1.0, True):
            with pytest.raises(ValueError, match=f.name):
                Config(**{f.name: bad})
    for change in ({"dt_hours": 0}, {"charge_efficiency": 1.1}, {"discharge_efficiency": 0}, {"min_soc": .96}, {"max_soc": 1.1}):
        with pytest.raises(ValueError):
            Config(**change)
    for prices in ([.05, np.nan], [], [-.1] * 8):
        with pytest.raises(ValueError, match="prices"):
            optimize_fleet(prices, fleet())
    for change, text in (({"arrival_hour": [.5, 1]}, "arrival_hour"), ({"departure_hour": [9, 8]}, "departure_hour"), ({"initial_soc": [.05, .4]}, "initial_soc"), ({"target_soc": [.96, .8]}, "target_soc")):
        for method in (optimize_fleet, charge_at_once):
            with pytest.raises(ValueError, match=text):
                method(np.full(8, .05), fleet(**change))
    with pytest.raises(ValueError, match="fleet"):
        synthetic_fleet(2.5)


def test_command_line(tmp_path):
    command = [sys.executable, "-m", "v2g", "--out", str(tmp_path), "--config"]
    (tmp_path / "small.json").write_text('{"vehicle_count": 30, "import_limit_kw": 80, "export_limit_kw": 30}')
    subprocess.run([*command, str(tmp_path / "small.json")], check=True, capture_output=True, cwd=ROOT)
    best = optimize_fleet(synthetic_prices(), synthetic_fleet(30), Config(import_limit_kw=80.0, export_limit_kw=30.0))
    summary = json.loads((tmp_path / "summary.json").read_text())["cases"]
    assert len(summary) == 4 and summary["also feed the grid"]["total_cost"] == pytest.approx(best["total_cost"]) and summary["charge at once"]["cars_ready_in_time"] == 30
    with (tmp_path / "vehicle_outcomes.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 30 and all(float(r["departure_soc"]) >= float(r["target_soc"]) - 1e-4 for r in rows)
    with (tmp_path / "grid_dispatch.csv").open() as f:
        rows = list(csv.DictReader(f))
    money = sum(float(r["price_per_kwh"]) * (float(r["import_kw"]) - float(r["export_kw"])) for r in rows)
    assert money == pytest.approx(best["energy_bought_cost"] - best["energy_sold_income"], rel=1e-5) and (tmp_path / "fleet_dispatch.png").read_bytes().startswith(b"\x89PNG")
    for name, text, message in (("impossible", '{"vehicle_count": 30, "import_limit_kw": 5}', "no schedule"), ("bad", '{"fleet": 1}', "fleet")):
        (tmp_path / f"{name}.json").write_text(text)
        r = subprocess.run([*command, str(tmp_path / f"{name}.json")], capture_output=True, text=True, cwd=ROOT)
        assert r.returncode == 2 and message in r.stderr and "Traceback" not in r.stderr
