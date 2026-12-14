"""Network build tests: component counts, ratings wiring, edge-case rejection."""

from __future__ import annotations

import numpy as np
import pytest

from feeder33 import build, config, feeder_data as fd, opf, profiles, scenarios
from feeder33.build import DuplicateNameError
from feeder33.feeder_data import TopologyError


@pytest.fixture(scope="module")
def profs():
    return profiles.build_profiles()


def test_component_counts_s2(profs):
    net = build.build_feeder_network(config.SCENARIOS["S2"], profs)
    assert len(net.buses) == 34                     # 33 feeder + 1 battery bus
    assert len(net.lines) == 32
    assert len(net.loads) == 32
    assert len(net.generators) == 1 + 1 + 32 + 6 + 3   # import, export, shed, pv, wind
    assert len(net.stores) == 1 and len(net.links) == 2
    assert list(net.snapshots) == list(range(24))


def test_s0_has_no_der_or_bess(profs):
    net = build.build_feeder_network(config.SCENARIOS["S0"], profs)
    carriers = set(net.generators.carrier)
    assert "solar" not in carriers and "wind" not in carriers
    assert len(net.stores) == 0 and len(net.links) == 0


def test_line_ratings_wired_from_rule(profs):
    net = build.build_feeder_network(config.SCENARIOS["S1"], profs)
    ratings = fd.branch_ratings_mva()
    for name, s_nom in net.lines.s_nom.items():
        assert float(s_nom) == pytest.approx(ratings[name], abs=1e-12)
    assert (net.lines.s_nom > 0).all()


def test_slack_generators_sit_at_bus_01(profs):
    net = build.build_feeder_network(config.SCENARIOS["S1"], profs)
    assert net.generators.loc["grid_import", "bus"] == config.SLACK_BUS
    assert net.generators.loc["grid_export", "bus"] == config.SLACK_BUS
    assert float(net.generators.loc["grid_export", "sign"]) == -1.0
    assert float(net.generators.loc["grid_export", "marginal_cost"]) == \
        pytest.approx(-config.EXPORT_CREDIT, abs=1e-12)


def test_load_p_set_matches_published_shape(profs):
    net = build.build_feeder_network(config.SCENARIOS["S0"], profs)
    p_pub, shape = fd.loads_p_mw(), np.asarray(profs["load"])
    for bus in ("bus_24", "bus_18", "bus_31"):
        expected = p_pub[bus] * shape
        got = net.loads_t.p_set[f"load_{bus}"].to_numpy()
        assert np.allclose(got, expected, atol=1e-12)
    assert float(net.loads_t.p_set.iloc[20].sum()) == pytest.approx(3.715, abs=1e-9)


def test_p_max_pu_wired_from_profiles(profs):
    net = build.build_feeder_network(config.SCENARIOS["S1"], profs)
    for bus in config.PV_UNITS:
        assert np.allclose(net.generators_t.p_max_pu[f"pv_{bus}"],
                           np.asarray(profs["solar"][bus]), atol=1e-12)
    for bus in config.WIND_UNITS:
        assert np.allclose(net.generators_t.p_max_pu[f"wind_{bus}"],
                           np.asarray(profs["wind"][bus]), atol=1e-12)


def test_disconnected_network_rejected(profs):
    with pytest.raises(TopologyError):
        build.build_feeder_network(config.SCENARIOS["S1"], profs,
                                   exclude_branches=("br_17_17_18",))


def test_duplicate_names_rejected():
    with pytest.raises(DuplicateNameError):
        build.validate_unique_names(["bus_01", "bus_02", "bus_01"], "bus")


def test_nan_profile_rejected_before_build(profs):
    bad = {"load": np.asarray(profs["load"]).copy(), "solar": dict(profs["solar"]),
           "wind": dict(profs["wind"]), "snapshots": np.arange(24)}
    bad["load"][10] = np.nan
    with pytest.raises(profiles.ProfileError):
        build.build_feeder_network(config.SCENARIOS["S0"], bad)


def test_zero_load_scale_solves_to_zero_flow(profs):
    net = build.build_feeder_network(config.SCENARIOS["S0"], profs, load_scale=0.0)
    st = opf.solve(net, demand_ok=True)
    assert st.ok and st.objective_usd == pytest.approx(0.0, abs=1e-9)
    assert float(np.abs(net.lines_t.p0.to_numpy()).max()) == pytest.approx(0.0, abs=1e-9)


def test_bess_removed_mutant_drops_storage(profs, monkeypatch):
    monkeypatch.setattr(config, "MUTANT", "bess_removed")
    net = build.build_feeder_network(config.SCENARIOS["S2"], profs)
    assert len(net.stores) == 0 and len(net.links) == 0
    assert len(net.buses) == 33                      # battery bus also absent


def test_bess_parameters_wired(profs):
    net = build.build_feeder_network(config.SCENARIOS["S2"], profs)
    store = net.stores.loc["bess"]
    assert float(store.e_nom) == pytest.approx(config.BESS_ENERGY_MWH, abs=1e-12)
    assert bool(store.e_cyclic)
    assert store.bus == f"{config.BESS_BUS}_batt"
    for lname in ("bess_ch", "bess_dis"):
        link = net.links.loc[lname]
        assert float(link.p_nom) == pytest.approx(config.BESS_POWER_MW, abs=1e-12)
        assert float(link.efficiency) == pytest.approx(config.BESS_ETA_CH, abs=1e-12)
        assert float(link.marginal_cost) == pytest.approx(config.BESS_DEGRADATION, abs=1e-12)


def test_der_scale_scales_p_nom(profs):
    net = build.build_feeder_network(config.SCENARIOS["S1"], profs, der_scale=2.0)
    for bus, p_nom in config.PV_UNITS.items():
        assert float(net.generators.loc[f"pv_{bus}", "p_nom"]) == \
            pytest.approx(2.0 * p_nom, abs=1e-12)


def test_s3_two_pass_rule_reported(profs):
    res, passes = scenarios.run_s3(profs)
    assert res.status.ok
    assert passes["k_used"] == pytest.approx(res.der_scale, abs=1e-12)
    assert 1.0 <= passes["k_used"] <= config.S3_K_MAX
    assert res.renewable_penetration_frac >= 1.0
