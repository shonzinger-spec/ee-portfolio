import json
import math
from dataclasses import replace
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from flyback_optimizer.design import (MU0, DesignSpec, ac_resistance_factor, air_gap_m, operating_point, optimize,
                                      read_csv, skin_depth_m)

ROOT = Path(__file__).resolve().parents[1]
SPEC = DesignSpec.from_json(ROOT / "data/example_design.json")
CORES, MATERIALS = read_csv(ROOT / "data/cores.csv"), read_csv(ROOT / "data/materials.csv")
WIRES = {row["wire_id"]: row for row in read_csv(ROOT / "data/wires.csv")}


def search(cores=CORES, materials=MATERIALS, **changes):
    return optimize(replace(SPEC, **changes), cores, materials, ROOT / "data")


@pytest.fixture(scope="module")
def result():
    return search()


def waveform(point, period, samples=200_000):
    """Primary and secondary current over one period, referred to the primary."""
    t = (np.arange(samples) + .5) / samples
    on = t < point.duty
    off = ~on & (t < point.duty + point.second_interval)
    primary = np.where(on, point.valley_a + point.ripple_a * t / point.duty, 0)
    secondary = np.where(off, point.peak_a - point.ripple_a * (t - point.duty) / point.second_interval, 0)
    return primary, secondary


@pytest.mark.parametrize("power", [2.0, 10.0, 11.5, 11.6, 21.0, 40.0])
def test_operating_point_carries_the_power(power):
    point = operating_point(SPEC, power)
    primary, secondary = waveform(point, 1e-5)
    assert SPEC.input_voltage_v * primary.mean() == pytest.approx(power, rel=1e-4)
    # The ripple follows from the voltage across the inductance during the on-time.
    assert point.ripple_a == pytest.approx(24 * point.duty * 1e-5 / 40e-6)
    assert point.valley_a >= -1e-12 and point.duty <= .4 and point.duty + point.second_interval <= 1 + 1e-12
    for current, fraction in ((primary, point.duty), (secondary, point.second_interval)):
        assert point.rms(fraction) == pytest.approx(np.sqrt(np.mean(current**2)), rel=1e-4)
        assert point.mean(fraction) == pytest.approx(current.mean(), rel=1e-4)
    # Volt-seconds balance at the fixed turns ratio: reflected voltage 24 * 0.4 / 0.6.
    assert 24 * point.duty == pytest.approx(16 * point.second_interval)


def test_low_power_stores_the_energy_of_each_pulse():
    point = operating_point(SPEC, 5.0)
    assert point.valley_a == pytest.approx(0) and .5 * 40e-6 * point.peak_a**2 * 1e5 == pytest.approx(5.0)
    assert operating_point(SPEC, 11.52 * 1.001).duty == .4


def test_ac_factor_against_known_solutions():
    # Dowell for one layer is x coth-like; compare with the diffusion equation solved directly.
    for h, layers in ((.5, 1), (1.5, 3), (2.7, 2)):
        diameter = 1e-3
        skin = (math.pi / 4) ** .75 * diameter / h
        total = 0.0
        for p in range(1, layers + 1):
            # Field across a foil of thickness h (in skin depths) rising from p-1 to p.
            k = 1 + 1j
            z = np.linspace(0, h, 20001)
            j = k * (p * np.cosh(k * z) - (p - 1) * np.cosh(k * (h - z))) / np.sinh(k * h)
            total += np.trapezoid(abs(j)**2, z) * h
        assert ac_resistance_factor(diameter, skin, layers, diameter) == pytest.approx(total / layers, rel=1e-6)
    assert ac_resistance_factor(1e-4, 1e-3, 1, 1e-4) == pytest.approx(1, abs=1e-3)
    assert ac_resistance_factor(1e-3, 2e-4, 1, 2e-3) < ac_resistance_factor(1e-3, 2e-4, 1, 1e-3)


def test_skin_depth_of_hot_copper():
    assert skin_depth_m(100e3, 20) == pytest.approx(209e-6, rel=.002)
    assert skin_depth_m(100e3, 100) / skin_depth_m(100e3, 20) == pytest.approx(math.sqrt(1 + .00393 * 80))


@pytest.mark.parametrize("turns", [9, 16, 30])
def test_gap_gives_the_inductance(turns):
    area, path = 60e-6, 55e-3
    gap = air_gap_m(turns, 40e-6, area, path, 2000)
    side = math.sqrt(area)
    reluctance = path / (2000 * MU0 * area) + gap / (MU0 * (side + gap) ** 2)
    assert turns**2 / reluctance == pytest.approx(40e-6)
    assert 0 < gap < side
    # Without field spreading the gap would come out too small.
    assert gap > MU0 * area * turns**2 / 40e-6 - path / 2000


def test_no_gap_exists_for_too_few_or_too_many_turns():
    assert air_gap_m(3, 40e-6, 60e-6, 55e-3, 2000) is None
    assert air_gap_m(60, 40e-6, 60e-6, 55e-3, 2000) is None


def test_best_design_by_hand(result):
    b = result["best"]
    core, wire = CORES[1], WIRES[b["wire_id"]]
    assert b["core_id"] == core["core_id"] and b["layers"] == math.ceil(b["turns"] / (17 // float(wire["insulated_diameter_mm"])))
    d = float(wire["bare_diameter_mm"]) * 1e-3
    area = math.pi * d * d / 4
    resistance = 1.724e-8 * (1 + .00393 * 80) * b["turns"] * .05 / area
    point = operating_point(SPEC, 20 + b["total_loss_w"])
    copper = 0
    for current in waveform(point, 1e-5):
        copper += resistance * (current.mean()**2 + b["ac_resistance_factor"] * current.var())
    assert b["copper_loss_w"] == pytest.approx(copper, rel=1e-3)
    swing = 40e-6 * 2.4 / 2 / (b["turns"] * 60e-6)
    assert b["core_loss_w"] == pytest.approx(4.8 * 1e5**1.45 * swing**2.6 * 60e-6 * .055)
    assert b["flux_density_at_limit_t"] == pytest.approx(40e-6 * 4 / (b["turns"] * 60e-6))
    assert b["window_fill_fraction"] == pytest.approx(2 * b["turns"] * area / 85e-6)
    assert b["total_loss_w"] == b["copper_loss_w"] + b["core_loss_w"]
    assert b["estimated_temperature_c"] == pytest.approx(25 + 28 * b["total_loss_w"])
    assert b["magnetics_efficiency_fraction"] == pytest.approx(20 / (20 + b["total_loss_w"]))


def test_every_listed_design_meets_every_limit(result):
    assert result["feasible_count"] + sum(result["rejected_by"].values()) == result["candidate_count"] == 1800
    losses = [c["total_loss_w"] for c in result["candidates"]]
    assert losses == sorted(losses) and result["best"] is result["candidates"][0]
    for c in result["candidates"]:
        core = next(x for x in CORES if x["core_id"] == c["core_id"])
        pitch = float(WIRES[c["wire_id"]]["insulated_diameter_mm"])
        assert c["flux_density_at_limit_t"] < .22 and c["peak_current_a"] <= 4 and c["estimated_temperature_c"] <= 100
        assert c["gap_mm"] <= float(core["max_gap_mm"]) and c["window_fill_fraction"] <= .3
        assert 2 * c["layers"] * pitch * float(core["winding_width_mm"]) <= float(core["Aw_mm2"])
    assert {c["layers"] for c in result["candidates"]} > {1}


def test_trade_off_between_the_two_losses(result):
    same = sorted((c["turns"], c["copper_loss_w"], c["core_loss_w"]) for c in result["candidates"]
                  if c["wire_id"] == "AWG20" and c["layers"] == 1 and c["core_id"].endswith("E30"))
    assert len(same) > 5
    assert np.all(np.diff([s[1] for s in same]) > 0) and np.all(np.diff([s[2] for s in same]) < 0)


@pytest.mark.parametrize("changes, reason", [
    (dict(output_power_w=60.0), "current limit"), (dict(input_voltage_v=12.0), "current limit"),
    (dict(max_flux_density_t=1e-9), "saturation"), (dict(max_temperature_c=26.0), "temperature"),
    (dict(primary_inductance_h=1e-7), "air gap"), (dict(window_fill_limit=.001), "window")])
def test_impossible_requests_have_no_answer(changes, reason):
    r = search(**changes)
    assert r["status"] == "infeasible" and r["best"] is None and r["rejected_by"][reason] > 0


def test_core_saturation_limit_applies_below_the_requested_one():
    weak = [{**MATERIALS[0], "Bsat_T": "0.1"}]
    assert max(c["flux_density_at_limit_t"] for c in search(materials=weak)["candidates"]) < .1


def test_layers_must_fit_the_window_height():
    # With the copper fill limit out of the way, only the stacked height of both windings can stop them.
    candidates = search(window_fill_limit=.9, primary_inductance_h=1.5e-4, current_limit_a=3.0, output_power_w=5.0)["candidates"]
    assert candidates
    for c in candidates:
        core = next(x for x in CORES if x["core_id"] == c["core_id"])
        height = float(core["Aw_mm2"]) / float(core["winding_width_mm"])
        assert 2 * c["layers"] * float(WIRES[c["wire_id"]]["insulated_diameter_mm"]) <= height


def test_layer_limit_applies():
    one = [{**c, "max_layers": "1"} for c in CORES]
    assert {c["layers"] for c in search(cores=one)["candidates"]} == {1}


@pytest.mark.parametrize("name", list(vars(SPEC)))
def test_every_setting_refuses_missing_and_negative_values(name):
    for bad in (math.nan, -1.0):
        with pytest.raises(ValueError, match=name):
            replace(SPEC, **{name: bad})


def test_other_bad_input_is_refused():
    for changes, message in ((dict(maximum_duty=1.0), "below 1"), (dict(window_fill_limit=1.0), "below 1"), (dict(max_temperature_c=20.0), "above ambient")):
        with pytest.raises(ValueError, match=message):
            replace(SPEC, **changes)
    with pytest.raises(ValueError, match="candidate limit"):
        search(max_candidates=1)
    with pytest.raises(ValueError, match="Ae_mm2"):
        search(cores=[{**CORES[0], "Ae_mm2": "nan"}])
    with pytest.raises(ValueError, match="missing material"):
        search(cores=[{**CORES[0], "material_id": "none"}])


def test_command_line_from_another_folder(tmp_path):
    base = [sys.executable, "-m", "flyback_optimizer", "--core-data", str(ROOT / "data/cores.csv"), "--material-data",
            str(ROOT / "data/materials.csv"), "--output", str(tmp_path / "out.json"), "--spec"]
    import os
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    assert subprocess.run(base + [str(ROOT / "data/example_design.json")], cwd=tmp_path, env=env, capture_output=True).returncode == 0
    assert json.loads((tmp_path / "out.json").read_text())["feasible_count"] > 0
    (tmp_path / "big.json").write_text(json.dumps({**vars(SPEC), "output_power_w": 2000}))
    assert subprocess.run(base + [str(tmp_path / "big.json")], cwd=tmp_path, env=env, capture_output=True).returncode == 2
