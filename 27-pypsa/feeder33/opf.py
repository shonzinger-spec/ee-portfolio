"""OPF execution wrapper and result extraction for the feeder scenarios.

The LP solved by ``n.optimize()`` (PyPSA 1.4 transport model) enforces:

  - active-power nodal balance at all 33 buses for all 24 h,
      sum(injections) = sum(withdrawals)   [MW, per bus and hour]
  - generator limits p_min_pu x p_nom <= p <= p_max_pu x p_nom
      (PV/wind availability is p_max_pu, so dispatch below available = curtailment)
  - branch thermal limits -s_nom <= p0 <= +s_nom (assumed ratings, MW)
  - BESS energy dynamics through the Store,
      e[t] = e[t-1] + eta_ch * p_ch - p_dis   (cyclic: e[23+] = e[0-])
    with charge/discharge link limits and degradation costs
  - the export sink (sign = -1 generator) bounded by EXPORT_CAP_MW
  - load shedding bounded by per-bus peak load (VOLL tripwire, expected 0)

Not enforced by the LP (documented simplification, see README): reactive
power flows, voltage magnitudes, and impedance-based flows.  Voltage and
losses are post-OPF estimates in postprocess.py.
"""

from __future__ import annotations

import contextlib
import io
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from feeder33 import config, feeder_data as fd
from feeder33.postprocess import (energy_balance_residual_mw, losses_estimate_mw,
                                  voltage_estimate_pu)


class SolveError(RuntimeError):
    """Raised when a caller demands a solved network and the LP did not solve."""


class InfeasibleError(SolveError):
    """Raised when the LP is reported infeasible by the solver."""


@dataclass
class SolveStatus:
    """Raw LP outcome with an explicit status flag (no silent failures)."""

    ok: bool
    termination: str
    objective_usd: float | None
    detail: str


@dataclass
class ScenarioResult:
    """Everything reported for one scenario; every number is traceable."""

    scenario_name: str
    status: SolveStatus
    der_scale: float = 1.0
    line_loading_frac: pd.DataFrame | None = None      # line x hour
    curtailment_mwh: float = 0.0                        # PV + wind, sum
    available_renewable_mwh: float = 0.0
    curtailment_rate: float = 0.0
    pv_curtailment_rate: float = 0.0
    wind_curtailment_rate: float = 0.0
    lmp_per_mwh: pd.DataFrame | None = None            # AC bus x hour
    unserved_energy_mwh: float = 0.0
    total_load_mwh: float = 0.0
    renewable_penetration_frac: float = 0.0
    import_mwh: float = 0.0
    export_mwh: float = 0.0
    bess_throughput_mwh: float = 0.0
    bess_degradation_cost_usd: float = 0.0
    losses_mwh_estimate: float = 0.0
    losses_peak_mw_estimate: float = 0.0
    v_min_pu_estimate: float = 1.0
    v_max_pu_estimate: float = 1.0
    v_estimate_at_peak: pd.Series | None = None         # bus -> pu at peak hour
    max_balance_residual_mw: float = 0.0
    cost_decomposition_err_usd: float = 0.0
    dispatch: dict[str, pd.DataFrame] = field(default_factory=dict)
    extras: dict[str, float] = field(default_factory=dict)


def solve(net, solver_name: str = "highs", demand_ok: bool = False) -> SolveStatus:
    """Run ``net.optimize()`` and package the outcome.

    Solver chatter is captured; ``demand_ok=True`` raises InfeasibleError /
    SolveError instead of returning a failed status (used by callers that
    assert solvability).
    """
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            status, cond = net.optimize(solver_name=solver_name, log_to_console=False,
                                        include_objective_constant=False)
    except Exception as exc:                     # solver/linopy raised outright
        detail = f"{type(exc).__name__}: {exc}"
        if demand_ok:
            raise SolveError(detail) from exc
        return SolveStatus(False, "exception", None, detail)
    ok = bool(status == "ok" and cond == "optimal")
    objective = None
    if ok:
        objective = float(net.objective)
    detail = "" if ok else f"{status}/{cond}; solver output: {buf.getvalue()[-400:]}"
    if demand_ok and not ok:
        raise InfeasibleError(detail or f"{status}/{cond}")
    return SolveStatus(ok, str(cond), objective, detail)


def ac_bus_names() -> list[str]:
    return fd.bus_names()


def extract_result(net, status: SolveStatus, scenario_name: str,
                   profiles: dict[str, object], der_scale: float = 1.0,
                   **extras) -> ScenarioResult:
    """Compute every reported metric from a solved network.

    Equations used (per hour t, per branch b, per unit u):
      line_loading_frac[b, t] = |p0[b, t]| / s_nom[b]
      available[u, t]         = p_max_pu[u, t] x p_nom[u]
      curtailment[u, t]       = max(available[u, t] - p[u, t], 0)
      curtailment_rate        = sum_u,t curtailment / sum_u,t available
      renewable_penetration   = sum_u,t p[u,t] (PV+wind) / sum load
      unserved_energy         = sum shed dispatch
      bess_throughput         = |p_ch| + |p_dis| (AC-side link flows, MWh)
      losses, voltage         -> postprocess.py (estimates, not LP quantities)
    """
    res = ScenarioResult(scenario_name=scenario_name, status=status,
                         der_scale=der_scale, **extras)
    if not status.ok:
        return res

    hours = net.snapshots
    s_nom = net.lines.s_nom.astype(float)
    p0 = net.lines_t.p0.reindex(columns=net.lines.index)
    res.line_loading_frac = p0.abs().div(s_nom, axis=1)

    # Curtailment over the renewable fleet.
    renewable = [c for c in net.generators.index
                 if net.generators.loc[c, "carrier"] in ("solar", "wind")]
    avail = net.generators_t.p_max_pu.reindex(columns=renewable).mul(
        net.generators.loc[renewable, "p_nom"], axis=1)
    disp = net.generators_t.p.reindex(columns=renewable)
    curt = (avail - disp).clip(lower=0.0)
    res.available_renewable_mwh = float(avail.to_numpy().sum())
    res.curtailment_mwh = float(curt.to_numpy().sum())
    res.curtailment_rate = (res.curtailment_mwh / res.available_renewable_mwh
                            if res.available_renewable_mwh > 0 else 0.0)
    pv_mask = net.generators.loc[renewable, "carrier"] == "solar"
    res.pv_curtailment_rate = _rate_for(curt.loc[:, pv_mask], avail.loc[:, pv_mask])
    res.wind_curtailment_rate = _rate_for(curt.loc[:, ~pv_mask], avail.loc[:, ~pv_mask])

    # Locational marginal prices ($/MWh) at the feeder (AC) buses.
    res.lmp_per_mwh = net.buses_t.marginal_price.reindex(columns=ac_bus_names())

    # Energy accounting.
    res.total_load_mwh = float(net.loads_t.p_set.to_numpy().sum())
    res.renewable_penetration_frac = (float(disp.to_numpy().sum())
                                      / res.total_load_mwh
                                      if res.total_load_mwh > 0 else 0.0)
    res.unserved_energy_mwh = float(
        net.generators_t.p[[c for c in net.generators_t.p.columns
                            if c.startswith("shed")]].to_numpy().sum())
    res.import_mwh = float(net.generators_t.p["grid_import"].sum())
    res.export_mwh = float(net.generators_t.p["grid_export"].sum())

    # BESS accounting (when present).
    if "bess_ch" in net.links.index:
        ch = net.links_t.p0["bess_ch"].astype(float)
        dis = net.links_t.p0["bess_dis"].astype(float)
        res.bess_throughput_mwh = float(ch.abs().sum() + dis.abs().sum())
        res.bess_degradation_cost_usd = float(
            (ch * net.links.loc["bess_ch", "marginal_cost"]).sum()
            + (dis * net.links.loc["bess_dis", "marginal_cost"]).sum())
        res.dispatch["bess_soc_mwh"] = net.stores_t.e.copy()
        res.dispatch["link_p0_mw"] = net.links_t.p0.copy()

    # Post-OPF estimates (not LP quantities; documented approximations).
    shape = profiles["load"]
    q_loads = fd.loads_q_mvar()
    v = voltage_estimate_pu(net, shape, q_loads)
    res.v_min_pu_estimate = float(v.to_numpy().min())
    res.v_max_pu_estimate = float(v.to_numpy().max())
    peak_hour = int(np.argmax(np.asarray(shape)))
    res.v_estimate_at_peak = v.iloc[peak_hour]

    losses = losses_estimate_mw(net, shape, q_loads)   # MW per hour
    res.losses_peak_mw_estimate = float(losses.max())
    res.losses_mwh_estimate = float(losses.sum())      # 1 h steps -> MWh

    res.max_balance_residual_mw = float(
        np.abs(energy_balance_residual_mw(net)).max())

    # Cost decomposition audit: objective == sum(marginal_cost x dispatch)
    # over generators plus links.  The export sink's negative marginal cost
    # contributes its credit as revenue (PyPSA prices dispatch, not sign).
    gen_cost = float((net.generators_t.p
                      * net.generators.marginal_cost).sum().sum())
    link_cost = float((net.links_t.p0 * net.links.marginal_cost).sum().sum())
    res.cost_decomposition_err_usd = abs(status.objective_usd
                                         - (gen_cost + link_cost))

    res.dispatch["gen_p_mw"] = net.generators_t.p.copy()
    res.dispatch["line_p0_mw"] = p0.copy()
    return res


def _rate_for(curt: pd.DataFrame, avail: pd.DataFrame) -> float:
    total_avail = float(avail.to_numpy().sum())
    if total_avail <= 0:
        return 0.0
    return float(curt.to_numpy().sum()) / total_avail
