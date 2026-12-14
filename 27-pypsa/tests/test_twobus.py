"""Hand-solvable 2-bus LP cases: dispatch, prices, congestion, curtailment.

Every expected number below is derived by hand in the comments.  The 2-bus
feeder is A (slack, grid at 80 $/MWh) - B (load) over one published branch
impedance; the LP is the same transport model as the 33-bus study.
"""

from __future__ import annotations

import numpy as np
import pytest

from feeder33 import build, config, opf, postprocess

GRID = config.GRID_IMPORT_PRICE          # 80 $/MWh
VOLL = config.VOLL                       # 5000 $/MWh
CREDIT = config.EXPORT_CREDIT            # 40 $/MWh


def _solve(**kwargs):
    net = build.build_twobus(**kwargs)
    status = opf.solve(net, demand_ok=True)
    return net, status


def test_unconstrained_dispatch_and_flat_price():
    # load 1 MW x 3 h, line 5 MVA: flow = 1.0, cost = 3 h x 1 MW x 80 = 240
    net, st = _solve(s_nom_mva=5.0, load_mw=1.0, snapshots=3)
    assert st.ok and st.objective_usd == pytest.approx(240.0, abs=1e-9)
    assert float(net.lines_t.p0["line_AB"].iloc[0]) == pytest.approx(1.0, abs=1e-9)
    mp = net.buses_t.marginal_price
    assert float(mp["A"].iloc[0]) == pytest.approx(GRID, abs=1e-6)
    assert float(mp["B"].iloc[0]) == pytest.approx(GRID, abs=1e-6)


def test_congestion_with_load_shedding_hand_prices():
    # line 0.6 MVA < load 1 MW: flow 0.6 + shed 0.4; per hour cost
    # 0.6*80 + 0.4*5000 = 48 + 2000 = 2048; 3 h -> 6144
    net, st = _solve(s_nom_mva=0.6, load_mw=1.0, snapshots=3, with_shed=True)
    assert st.ok and st.objective_usd == pytest.approx(6144.0, abs=1e-6)
    assert float(net.lines_t.p0["line_AB"].iloc[0]) == pytest.approx(0.6, abs=1e-9)
    assert float(net.generators_t.p["shed_B"].iloc[0]) == pytest.approx(0.4, abs=1e-9)
    mp = net.buses_t.marginal_price
    assert float(mp["A"].iloc[0]) == pytest.approx(GRID, abs=1e-6)
    assert float(mp["B"].iloc[0]) == pytest.approx(VOLL, abs=1e-6), \
        "constrained-bus price must exceed the unconstrained 80 $/MWh"


def test_pv_surplus_curtailment_rate_one_third():
    # pv available 1.5 MW, load 1 MW, line 0.6 (flow interior at 0): pv serves
    # the load, curtails 0.5 -> rate 0.5/1.5 = 1/3.  With the line interior,
    # both buses form one market priced by the marginal pv: LMP = 0 everywhere.
    net, st = _solve(s_nom_mva=0.6, load_mw=1.0, snapshots=1, pv_available_mw=1.5)
    assert st.ok and st.objective_usd == pytest.approx(0.0, abs=1e-9)
    assert float(net.generators_t.p["pv_B"].iloc[0]) == pytest.approx(1.0, abs=1e-9)
    mp = net.buses_t.marginal_price
    assert float(mp["B"].iloc[0]) == pytest.approx(0.0, abs=1e-6)
    assert float(mp["A"].iloc[0]) == pytest.approx(0.0, abs=1e-6)
    avail = float(net.generators_t.p_max_pu["pv_B"].iloc[0]) * 1.5
    rate = (avail - float(net.generators_t.p["pv_B"].iloc[0])) / avail
    assert rate == pytest.approx(1.0 / 3.0, abs=1e-9)


def test_pv_below_load_fully_used():
    # pv available 0.5 MW < load 1 MW: pv 0.5 + grid 0.5 through the line
    net, st = _solve(s_nom_mva=0.6, load_mw=1.0, snapshots=1, pv_available_mw=0.5)
    assert st.ok
    assert float(net.generators_t.p["pv_B"].iloc[0]) == pytest.approx(0.5, abs=1e-9)
    assert float(net.lines_t.p0["line_AB"].iloc[0]) == pytest.approx(0.5, abs=1e-9)
    assert float(net.buses_t.marginal_price["B"].iloc[0]) == pytest.approx(GRID, abs=1e-6)


def test_export_sink_sets_price_at_credit():
    # pv available 1.5, load 1.0, no line limit issue: surplus 0.5 is exported
    # and the export sink (40 $/MWh credit) is the marginal "unit" -> LMP 40
    net, st = _solve(s_nom_mva=5.0, load_mw=1.0, snapshots=1,
                     pv_available_mw=1.5, with_export=True)
    assert st.ok
    assert float(net.generators_t.p["grid_export"].iloc[0]) == pytest.approx(0.5, abs=1e-9)
    assert float(net.buses_t.marginal_price["B"].iloc[0]) == pytest.approx(CREDIT, abs=1e-6)


def test_export_cap_binds_and_rest_is_curtailed():
    # pv available 5.0, load 1.0: export capped at 2.0, curtail 2.0
    net, st = _solve(s_nom_mva=5.0, load_mw=1.0, snapshots=1,
                     pv_available_mw=5.0, with_export=True)
    assert st.ok
    assert float(net.generators_t.p["grid_export"].iloc[0]) == pytest.approx(2.0, abs=1e-9)
    disp = float(net.generators_t.p["pv_B"].iloc[0])
    assert disp == pytest.approx(3.0, abs=1e-9)          # load + capped export
    rate = (5.0 - disp) / 5.0
    assert rate == pytest.approx(0.4, abs=1e-9)


def test_voltage_drop_hand_value():
    # v_B = 1 - (R*P + X*Q)/V^2 = 1 - (0.0922*1.0 + 0.047*0.6)/12.66^2
    #     = 1 - 0.1204/160.2756 = 0.99924879 (hand, 8 dp)
    net, st = _solve(s_nom_mva=5.0, load_mw=1.0, q_load_mvar=0.6)
    assert st.ok
    v = postprocess.voltage_estimate_pu(net, np.ones(1), {"B": 0.6})
    assert float(v["B"].iloc[0]) == pytest.approx(0.99924879, abs=1e-8)
    assert float(v["A"].iloc[0]) == pytest.approx(1.0, abs=1e-15)


def test_loss_estimate_hand_value():
    # P_loss = (P^2 + Q^2)*R/V^2 = (1 + 0.36)*0.0922/160.2756 MW = 7.82352e-4
    net, st = _solve(s_nom_mva=5.0, load_mw=1.0, q_load_mvar=0.6)
    assert st.ok
    losses = postprocess.losses_estimate_mw(net, np.ones(1), {"B": 0.6})
    assert float(losses.iloc[0]) == pytest.approx(7.82352e-4, abs=1e-9)


def test_radial_flow_identity_lossless_lp():
    # Transport model: branch flow equals the downstream load exactly.
    net, st = _solve(s_nom_mva=5.0, load_mw=1.7, snapshots=4,
                     load_shape=(0.5, 0.8, 1.0, 0.6))
    assert st.ok
    expected = 1.7 * np.asarray([0.5, 0.8, 1.0, 0.6])
    assert np.allclose(net.lines_t.p0["line_AB"].to_numpy(), expected, atol=1e-9)


def test_over_generation_must_take_is_infeasible():
    # must-take PV 1.5 MW vs load 1.0 MW behind a 0.6 MVA branch with no
    # shed/no export: the surplus has nowhere to go -> INFEASIBLE (flagged,
    # not a crash).  The production scenarios avoid this by allowing
    # curtailment (documented design decision).
    net = build.build_twobus(s_nom_mva=0.6, load_mw=1.0,
                             pv_available_mw=1.5, pv_must_take=True)
    status = opf.solve(net, demand_ok=False)
    assert not status.ok
    assert status.termination == "infeasible"
    with pytest.raises(opf.InfeasibleError):
        opf.solve(net, demand_ok=True)


def test_zero_load_night_case():
    # zero load: zero flow, zero cost; the balance dual is degenerate with no
    # marginal demand and the solver returns 0 (not the 80 $/MWh grid price)
    net, st = _solve(s_nom_mva=5.0, load_mw=0.0)
    assert st.ok and st.objective_usd == pytest.approx(0.0, abs=1e-9)
    assert float(net.lines_t.p0["line_AB"].iloc[0]) == pytest.approx(0.0, abs=1e-9)
    assert abs(float(net.buses_t.marginal_price["B"].iloc[0])) <= 1e-6
