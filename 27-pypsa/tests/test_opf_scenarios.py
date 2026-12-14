"""Solver-backed scenario tests with hand-computed references.

The 33-bus LPs are small; results are shared through module fixtures so the
whole file costs about ten solves.  References come from the published table
and the equations in postprocess.py / opf.py.
"""

from __future__ import annotations

import numpy as np
import pytest

from feeder33 import config, feeder_data as fd, opf, profiles, scenarios


@pytest.fixture(scope="module")
def profs():
    return profiles.build_profiles()


@pytest.fixture(scope="module")
def s0(profs):
    return scenarios.run_scenario(config.SCENARIOS["S0"], profs)


@pytest.fixture(scope="module")
def s1(profs):
    return scenarios.run_scenario(config.SCENARIOS["S1"], profs)


@pytest.fixture(scope="module")
def s2(profs):
    return scenarios.run_scenario(config.SCENARIOS["S2"], profs)


@pytest.fixture(scope="module")
def s3(profs):
    res, _passes = scenarios.run_s3(profs)
    return res


def test_all_scenarios_solve(s0, s1, s2, s3):
    for res in (s0, s1, s2, s3):
        assert res.status.ok, res.status.detail
        assert res.status.termination == "optimal"


def test_all_scenarios_integrity(s0, s1, s2, s3):
    """Balance audit, cost decomposition audit and zero unserved energy."""
    for res in (s0, s1, s2, s3):
        assert res.max_balance_residual_mw < config.TOL_BALANCE_MW
        assert res.cost_decomposition_err_usd < 1e-4
        assert res.unserved_energy_mwh == pytest.approx(0.0, abs=1e-9)


def test_all_scenarios_loading_within_limits(s0, s1, s2, s3):
    for res in (s0, s1, s2, s3):
        llf = res.line_loading_frac.to_numpy()
        assert np.all(llf >= 0.0)
        assert np.all(llf <= 1.0 + 1e-9)      # thermal limits are LP constraints


def test_all_lmps_within_sane_bounds(s0, s1, s2, s3):
    for res in (s0, s1, s2, s3):
        mp = res.lmp_per_mwh.to_numpy()
        assert np.all(mp >= -1e-6)            # export credit floor: no negative prices
        assert np.all(mp <= config.VOLL + 1e-6)


def test_s0_import_equals_load_no_der(s0):
    assert s0.curtailment_rate == pytest.approx(0.0, abs=1e-12)
    assert s0.import_mwh == pytest.approx(s0.total_load_mwh, abs=1e-6)
    assert s0.export_mwh == pytest.approx(0.0, abs=1e-9)
    assert s0.renewable_penetration_frac == pytest.approx(0.0, abs=1e-12)


def test_s0_trunk_flow_identity(s0):
    """Radial + lossless LP: branch 1 carries the whole published load."""
    shape = np.asarray(profiles.build_profiles()["load"])
    p0 = s0.dispatch["line_p0_mw"]["br_01_01_02"].to_numpy()
    assert np.allclose(p0, fd.PUBLISHED_TOTAL_LOAD_MW * shape, atol=1e-6)


def test_s0_lmps_flat_at_grid_price(s0):
    mp = s0.lmp_per_mwh.to_numpy()
    assert np.allclose(mp, config.GRID_IMPORT_PRICE, atol=1e-6)


def test_s0_no_line_binding_but_thermal_headroom(s0):
    # 1.5x rating rule leaves ~33% headroom at the peak hour in the baseline
    assert float(s0.line_loading_frac.to_numpy().max()) < 0.99


def test_s0_voltage_minimum_matches_hand_and_published(s0):
    # Hand: v18 = 1 - sum over path 1-2-...-18 of (R*P + X*Q)/12.66^2
    #     = 0.91896 pu at 100 % load (published table; see README derivation).
    # Published AC base case: 0.9131 pu at bus 18 - the linear estimate sits
    # about 0.006 away, which is the documented estimate quality.
    assert s0.v_min_pu_estimate == pytest.approx(0.91896, abs=5e-4)
    assert abs(s0.v_min_pu_estimate - fd.PUBLISHED_V_MIN_PU) < 0.01
    assert s0.v_estimate_at_peak.idxmin() == "bus_18"
    assert s0.v_max_pu_estimate == pytest.approx(1.0, abs=1e-9)


def test_s0_branch1_peak_loss_hand_value(s0, s1, s2):
    # (3.715^2 + 2.3^2) * 0.0922 / 12.66^2 = 10.9824e-3 MW at the peak hour
    shape = np.asarray(profiles.build_profiles()["load"])
    p_br1 = float(s0.dispatch["line_p0_mw"]["br_01_01_02"].iloc[20])
    q_br1 = fd.PUBLISHED_TOTAL_REACTIVE_MVAR * shape[20]
    br1_loss = (p_br1 ** 2 + q_br1 ** 2) * 0.0922 / config.V_LL_KV ** 2
    assert br1_loss == pytest.approx(10.9824e-3, abs=1e-8)
    assert s0.losses_mwh_estimate > 0.0
    assert s0.losses_peak_mw_estimate > br1_loss        # other branches add
    # DER displaces grid flow, so the estimated technical losses shrink
    assert s0.losses_mwh_estimate > s1.losses_mwh_estimate
    assert s0.losses_mwh_estimate > s2.losses_mwh_estimate

    # Independent name-aligned I^2R total: pair every branch's LP flow with
    # its own published resistance.  This catches resistance/branch mispairing.
    parent, _children, order = fd.build_tree(fd.branches())
    q_loads = fd.loads_q_mvar()
    hourly = []
    for hour, scale in enumerate(shape):
        total = 0.0
        for branch in fd.branches():
            downstream = fd.downstream_buses(order, parent, branch.bus_to)
            downstream.add(branch.bus_to)
            q_flow = sum(q_loads[bus] for bus in downstream) * scale
            p_flow = float(s0.dispatch["line_p0_mw"][branch.name].iloc[hour])
            total += (p_flow**2 + q_flow**2) * branch.r_ohm / config.V_LL_KV**2
        hourly.append(total)
    assert s0.losses_peak_mw_estimate == pytest.approx(max(hourly), abs=1e-10)
    assert s0.losses_mwh_estimate == pytest.approx(sum(hourly), abs=1e-8)


def test_s1_high_der_curtails_and_penetration_below_target(s1):
    assert s1.curtailment_rate > 0.05            # the stress materializes
    assert 0.3 < s1.renewable_penetration_frac < 1.0
    assert s1.export_mwh > 0.0                   # surplus flows to the grid


def test_congestion_binds_in_high_der_scenarios(s1, s2, s3):
    for res in (s1, s2, s3):
        assert float(res.line_loading_frac.to_numpy().max()) >= 0.999


def test_congestion_decouples_lmps(s1, s3):
    """A binding branch must split bus prices within the same hour."""
    for res in (s1, s3):
        llf = res.line_loading_frac
        binding = (llf >= 0.999).any(axis=1)     # hours with a binding branch
        assert binding.any()
        spread = (res.lmp_per_mwh.max(axis=1) - res.lmp_per_mwh.min(axis=1))
        assert float(spread[binding].max()) > 1e-3


def test_s2_bess_reduces_curtailment_vs_s1(s1, s2):
    assert s2.curtailment_rate < s1.curtailment_rate
    assert s2.bess_throughput_mwh > 0.5
    assert s2.bess_degradation_cost_usd > 0.0
    assert s2.status.objective_usd < s1.status.objective_usd


def test_s2_soc_ledger_and_bounds(s2):
    """Store ledger: e[t] - e[t-1] = eta_ch*p_ch[t] - p_dis[t] for t >= 1
    (hour 0 involves the free cyclic start level and is excluded)."""
    soc = s2.dispatch["bess_soc_mwh"]["bess"]
    links = s2.dispatch["link_p0_mw"]
    ch, dis = links["bess_ch"], links["bess_dis"]
    assert float(soc.min()) >= -1e-6
    assert float(soc.max()) <= config.BESS_ENERGY_MWH + 1e-6
    for t in range(1, 24):
        delta = float(soc.iloc[t] - soc.iloc[t - 1])
        expect = config.BESS_ETA_CH * float(ch.iloc[t]) - float(dis.iloc[t])
        assert delta == pytest.approx(expect, abs=1e-6)


def test_s2_export_and_import_caps_respected(s2):
    net = None  # caps are visible through the dispatch frames
    gen = s2.dispatch["gen_p_mw"]
    assert float(gen["grid_export"].max()) <= config.EXPORT_CAP_MW + 1e-6
    assert float(gen["grid_import"].max()) <= config.GRID_IMPORT_P_NOM + 1e-6
    assert float(gen["grid_import"].min()) >= -1e-6


def test_s3_penetration_target_reached(s3, s2):
    assert s3.renewable_penetration_frac >= 1.0
    assert s3.der_scale > 1.5                    # the fleet was genuinely scaled
    assert s3.curtailment_rate > s2.curtailment_rate  # oversizing curtails more
    # 100% is a generation-share target, not islanding: hourly import remains.
    assert s3.import_mwh > 0.0


def test_pv_sweep_curtailment_monotone(profs):
    sweep = scenarios.pv_sweep(profs)
    rates = [rate for _m, rate in sweep]
    assert [m for m, _r in sweep] == list(config.SWEEP_MULTIPLIERS)
    for lo, hi in zip(rates, rates[1:]):
        assert hi >= lo - 1e-12
    assert rates[-1] > rates[0] + 0.01


def test_replay_determinism(profs):
    a, b = scenarios.replay_s1(profs)
    assert a.status.objective_usd == b.status.objective_usd
    for key in ("gen_p_mw", "line_p0_mw"):
        delta = np.abs(a.dispatch[key].to_numpy() - b.dispatch[key].to_numpy()).max()
        assert float(delta) == 0.0
    assert a.curtailment_rate == b.curtailment_rate
    assert float(np.abs(a.lmp_per_mwh.to_numpy() - b.lmp_per_mwh.to_numpy()).max()) == 0.0
