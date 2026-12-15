import numpy as np
import pytest

from dcpue.model import (InfeasiblePlantError, PlantConfig, enumerate_candidates,
                         load_profile, optimize_profile, wet_bulb_stull)


def test_wet_bulb_stull_range_and_humidity_direction():
    assert 13.0 < wet_bulb_stull(20.0, 50.0) < 15.0
    assert wet_bulb_stull(20.0, 80.0) > wet_bulb_stull(20.0, 30.0)
    with pytest.raises(ValueError):
        wet_bulb_stull(20.0, 100.0)


def test_cold_ambient_enables_economizer_and_load_balances():
    choices = enumerate_candidates(1000.0, wet_bulb_stull(5.0, 50.0))
    assert any(c["economizer_load_kw"] > 0 for c in choices)
    for c in choices:
        assert c["economizer_load_kw"] + c["mechanical_cooling_load_kw"] == pytest.approx(c["cooling_load_kw"])
        assert c["tower_heat_rejection_kw"] <= c["tower_capacity_kw"] + 1e-9
        assert c["pue"] >= 1.0


def test_hot_ambient_uses_mechanical_cooling():
    wb = wet_bulb_stull(38.0, 75.0)
    best = min(enumerate_candidates(1000.0, wb), key=lambda c: c["cooling_power_kw"])
    assert best["economizer_load_kw"] == 0.0
    assert best["chiller_count"] > 0


def test_forecast_optimizer_returns_feasible_dispatch_and_reference_energy():
    profile = load_profile("data/example_profile.csv")
    out = optimize_profile(profile)
    assert len(out["dispatch"]) == 48
    assert out["summary"]["it_energy_kwh"] > 0
    assert out["summary"]["facility_energy_kwh"] > out["summary"]["it_energy_kwh"]
    assert out["summary"]["average_pue"] > 1.0
    assert all(c["tower_heat_rejection_kw"] <= c["tower_capacity_kw"] + 1e-9 for c in out["dispatch"])
    assert all(0 <= c["chiller_count"] <= PlantConfig().chillers for c in out["dispatch"])


def test_infeasible_small_plant_is_reported():
    cfg = PlantConfig(tower_cells=1, tower_cell_capacity_kw=10,
                      chillers=1, chiller_capacity_kw=10)
    with pytest.raises(InfeasiblePlantError):
        enumerate_candidates(1000.0, 25.0, cfg)
