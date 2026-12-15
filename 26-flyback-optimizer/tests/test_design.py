import json
from pathlib import Path

import pytest

from flyback_optimizer.design import DesignSpec, ac_resistance_factor, optimize, read_csv, skin_depth_m

ROOT = Path(__file__).resolve().parents[1]


def load_spec():
    return DesignSpec.from_json(ROOT / "data/example_design.json")


def test_example_search_returns_feasible_ranked_candidates():
    result = optimize(load_spec(), read_csv(ROOT / "data/cores.csv"), read_csv(ROOT / "data/materials.csv"))
    assert result["status"] == "feasible"
    assert result["best"] is result["candidates"][0]
    assert result["best"]["flux_density_t"] < 0.22
    assert result["best"]["gap_mm"] > 0
    assert result["best"]["window_fill_fraction"] <= 0.3
    assert result["best"]["estimated_core_temperature_c"] <= 100
    assert all(a["total_loss_w"] <= b["total_loss_w"] for a, b in zip(result["candidates"], result["candidates"][1:]))


def test_higher_frequency_reduces_skin_depth_and_adds_ac_penalty():
    assert skin_depth_m(200_000, 80) < skin_depth_m(100_000, 80)
    assert ac_resistance_factor(0.8e-3, 0.05e-3, 3) > ac_resistance_factor(0.8e-3, 0.05e-3, 1)


def test_candidate_limit_fails_closed():
    spec = load_spec()
    limited = DesignSpec(**{**spec.__dict__, "max_candidates": 1})
    with pytest.raises(ValueError, match="candidate limit"):
        optimize(limited, read_csv(ROOT / "data/cores.csv"), read_csv(ROOT / "data/materials.csv"))


def test_impossible_flux_limit_returns_infeasible():
    spec = load_spec()
    impossible = DesignSpec(**{**spec.__dict__, "max_flux_density_t": 1e-9})
    result = optimize(impossible, read_csv(ROOT / "data/cores.csv"), read_csv(ROOT / "data/materials.csv"))
    assert result["status"] == "infeasible"
    assert result["best"] is None


def test_invalid_duty_cycle_rejected(tmp_path):
    path = tmp_path / "bad.json"
    data = json.loads((ROOT / "data/example_design.json").read_text())
    data["duty_cycle"] = 1
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="duty_cycle"):
        DesignSpec.from_json(path)
