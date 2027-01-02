import csv
import json
import math
import subprocess
import sys
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest

from traction.model import Config, Store, compare_sizes, expand, load, simulate

ROOT = Path(__file__).resolve().parents[1]
CFG, SEGMENTS = load(ROOT / "examples/demo.json")
H = 1 / 3600


def demo(dt=1.0, repeat=1, **change):
    return simulate(np.tile(expand(SEGMENTS, dt), repeat), replace(CFG, dt_s=dt, **change))


def test_store_by_hand():
    s = Store(10, .2, .8, .5, 100, 60, .9, .8)
    assert s.feasible(50, 5, .01) == 50 and s.feasible(500, 5, .01) == 100 and s.feasible(-500, 5, .01) == -60
    assert s.feasible(100, 2.5, .01) == pytest.approx(.5 * .9 / .01) and s.feasible(-60, 7.9, .01) == pytest.approx(-.1 / .8 / .01)
    assert s.feasible(10, 2, .01) == 0 and s.feasible(-10, 8, .01) == 0
    assert s.after(90, 5, .01) == pytest.approx(4) and s.after(-50, 5, .01) == pytest.approx(5.4)


def test_first_steps_by_hand():
    r = simulate(np.array([420.0, 420.0]), CFG)
    slow = 420 * (1 - math.exp(-1 / 20))
    cap = 420 - slow
    assert r["battery_power_kw"][0] == pytest.approx(slow) and r["cap_power_kw"][0] == pytest.approx(cap)
    left = 1 - cap * H / .98
    assert r["cap_soc"][1] == pytest.approx(left / 2) and r["battery_soc"][1] == pytest.approx((36 - slow * H / .96) / 60)
    slow += (420 - slow) * (1 - math.exp(-1 / 20))
    assert r["battery_power_kw"][1] == pytest.approx(slow + (1 - left) * 3600 / 120)
    assert r["battery_only_power_kw"][0] == 250 and r["battery_only_soc"][1] == pytest.approx((36 - 250 * H / .96) / 60)


@pytest.mark.parametrize("dt", [1.0, .5, .1, .05])
def test_result_does_not_depend_on_the_time_step(dt):
    r = demo(dt)["hybrid"]
    assert r["battery_peak_kw"] == pytest.approx(180, rel=.01) and r["battery_throughput_kwh"] == pytest.approx(4.05, rel=.005)
    assert r["traction_unserved_kwh"] == pytest.approx(0, abs=1e-9) and r["braking_energy_lost_kwh"] == pytest.approx(0, abs=1e-9)


def test_demo_against_the_battery_alone():
    r = demo()
    with_cap, alone = r["hybrid"], r["battery_only"]
    assert alone["battery_peak_kw"] == 250 and with_cap["battery_rms_kw"] < .8 * alone["battery_rms_kw"]
    # By hand: power above 250 kW is not served, and braking above 120 kW is lost.
    assert alone["traction_unserved_kwh"] == pytest.approx((170 + 100 + 150) * 8 * H) and alone["braking_energy_lost_kwh"] == pytest.approx((380 * 7 + 330 * 8 + 380 * 8) * H)
    assert with_cap["traction_served_kwh"] == pytest.approx(14560 * H)
    assert with_cap["battery_throughput_kwh"] > alone["battery_throughput_kwh"]  # it moves more energy, because it serves more
    assert with_cap["battery_throughput_per_kwh_served"] < .85 * alone["battery_throughput_per_kwh_served"]
    assert .1 < r["cap_soc"].min() < .13 and r["cap_soc"].max() < .9


def test_many_trips_in_a_row_do_not_drift():
    r = demo(repeat=6)
    n = len(r["time_s"]) // 6
    assert r["cap_soc"][5 * n:] == pytest.approx(r["cap_soc"][4 * n:5 * n], abs=2e-3)
    assert r["hybrid"]["battery_peak_kw"] == pytest.approx(180, abs=1) and r["hybrid"]["traction_unserved_kwh"] == pytest.approx(0, abs=1e-9)


def test_capacitor_returns_to_rest():
    r = simulate(np.zeros(900), replace(CFG, capacitor=replace(CFG.capacitor, initial_soc=.9)))
    assert r["cap_soc"][120] == pytest.approx(.5 + .4 * math.exp(-1), abs=.01) and r["cap_soc_end"][-1] == pytest.approx(.5, abs=1e-3)


def test_never_loses_braking_energy_while_the_battery_supplies():
    rng = np.random.default_rng(168)
    for _ in range(40):
        demand = np.repeat(rng.uniform(-900, 900, 40), 6)
        r = simulate(demand, replace(CFG, capacitor=replace(CFG.capacitor, capacity_kwh=.5)))
        total = r["battery_power_kw"] + r["cap_power_kw"]
        assert total + r["unserved_kw"] - r["lost_braking_kw"] == pytest.approx(demand, abs=1e-9)
        lost, short = r["lost_braking_kw"] > 1e-6, r["unserved_kw"] > 1e-6
        assert lost.any() and short.any()
        assert np.all(r["battery_power_kw"][lost] <= 1e-9) and np.all(r["battery_power_kw"][short] >= -1e-9)
        for name, store in (("battery", CFG.battery), ("cap", CFG.capacitor)):
            p, soc = r[f"{name}_power_kw"], r[f"{name}_soc_end"]
            assert p.max() <= store.discharge_kw + 1e-9 and p.min() >= -store.charge_kw - 1e-9
            assert soc.min() >= store.min_soc - 1e-9 and soc.max() <= store.max_soc + 1e-9


def test_energy_adds_up():
    r = demo()
    b, c = r["battery_power_kw"], r["cap_power_kw"]
    losses = H * sum(np.sum(np.where(p > 0, p * (1 / d - 1), -p * (1 - e))) for p, d, e in ((b, .96, .94), (c, .98, .98)))
    assert r["conversion_losses_kwh"] == pytest.approx(losses)
    assert r["stored_energy_change_kwh"] == pytest.approx(60 * (r["battery_soc_end"][-1] - .6) + 2 * (r["cap_soc_end"][-1] - .5))
    assert r["hybrid"]["battery_equivalent_full_cycles"] == pytest.approx(np.abs(b).sum() * H / (2 * 45))
    assert r["hybrid"]["battery_rms_kw"] == pytest.approx(math.sqrt(np.mean(b**2)))
    braking = simulate(np.array([-50.0] * 5), CFG)["hybrid"]
    assert braking["battery_throughput_per_kwh_served"] is None and braking["battery_peak_kw"] > 0


def test_capacitor_sizes():
    rows = compare_sizes(CFG, SEGMENTS)
    assert [r["capacitor_kwh"] for r in rows] == [.25, .5, 1, 1.5, 2, 3, 4]
    assert rows[0]["traction_unserved_kwh"] > .2 and rows[4]["battery_peak_kw"] == pytest.approx(demo()["hybrid"]["battery_peak_kw"])
    small = replace(CFG.capacitor, capacity_kwh=.5, discharge_kw=125, charge_kw=125)
    assert rows[1]["braking_energy_lost_kwh"] == pytest.approx(demo(capacitor=small)["hybrid"]["braking_energy_lost_kwh"])


def test_bad_input_is_refused():
    for item in fields(Store):
        for bad in (math.nan, -1.0):
            with pytest.raises(ValueError, match=item.name):
                replace(CFG.battery, **{item.name: bad})
    for change in ({"initial_soc": .95}, {"max_soc": 1.2}, {"eta_charge": 1.1}):
        with pytest.raises(ValueError):
            replace(CFG.battery, **change)
    for name in ("dt_s", "filter_s", "recovery_s", "capacitor_rest_soc"):
        with pytest.raises(ValueError, match=name):
            replace(CFG, **{name: math.nan})
    for change in ({"dt_s": 6.0}, {"capacitor_rest_soc": .99}):
        with pytest.raises(ValueError):
            replace(CFG, **change)
    for demand in ([], [1.0, math.nan], [[1.0]]):
        with pytest.raises(ValueError, match="profile"):
            simulate(np.array(demand), CFG)
    for seconds in (1.5, 0, -1):
        with pytest.raises(ValueError, match="multiple"):
            expand([{"duration_s": seconds, "power_kw": 1}], 1.0)


def test_command_line(tmp_path):
    command = [sys.executable, "-m", "traction", "--out", str(tmp_path), "--config"]
    subprocess.run([*command, str(ROOT / "examples/demo.json")], check=True, capture_output=True)
    s = json.loads((tmp_path / "summary.json").read_text())
    assert s["with_capacitor"]["battery_peak_kw"] < 181 and s["battery_alone"]["battery_peak_kw"] == 250
    with (tmp_path / "power_soc_profile.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 156 and float(rows[0]["power_demand_kw"]) == 420 and float(rows[3]["cap_power_kw"]) == pytest.approx(demo()["cap_power_kw"][3], rel=1e-6)
    assert len((tmp_path / "capacitor_sizes.csv").read_text().splitlines()) == 8 and (tmp_path / "hybrid_storage.png").read_bytes().startswith(b"\x89PNG")
    (tmp_path / "bad.json").write_text('{"duty_segments": [], "battery_max_kw": 3}')
    r = subprocess.run([*command, str(tmp_path / "bad.json")], capture_output=True, text=True)
    assert r.returncode == 2 and "Traceback" not in r.stderr
