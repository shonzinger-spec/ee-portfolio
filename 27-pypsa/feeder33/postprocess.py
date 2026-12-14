"""Post-OPF estimates: voltage profile, technical losses, energy balance.

These quantities are NOT part of the LP (the transport model is active-power
only).  They are deterministic functions of the published table and the LP
flows, documented as estimates:

  Voltage (dist-flow linearization along the radial tree, V0 = 1.0 pu):

      v[child] = v[parent] - (R_ohm * P_MW + X_ohm * Q_MVAr) / V_LL_kV^2

    with P from the LP branch flows and Q the fixed reactive load downstream
    of the branch (DER is modeled at unity power factor, IEEE 1547-style, so
    it contributes no reactive flow).  The drop term is dimensionless:
    [ohm x MW / kV^2] = 1.  This linearization ignores the voltage dependence
    of the true AC power flow, so it is an estimate, not a power flow solution.

  Losses (I^2R with the flat-voltage assumption):

      P_loss[b, t] = (P[b, t]^2 + Q[b, t]^2) * R_ohm[b] / V_LL_kV^2    [MW]

    summed over branches per hour.  The LP itself is lossless (transport
    model), so this estimate is the honest way to report technical losses;
    it runs somewhat below a full AC solution because upstream flows carry
    no loss loading and the voltage is assumed flat 1.0 pu.

  Energy balance residual (audit of the LP solution itself):

      residual[t] = sum_g sign_g * p[g, t] - sum_loads p_set[., t]
                    + sum_links (-p0[link, t] + eta_link * p0[link, t])

    where the link term is -p0 at bus0 and +eta*p0 at bus1; expect ~0.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from feeder33 import config


class TreeError(ValueError):
    """Raised when the lines of a built network are not a root-oriented tree."""


def slack_bus(net) -> str:
    """Bus of the substation generator for either builder.

    The 33-bus builder names it ``grid_import``; the 2-bus hand builder
    names it ``grid``.
    """
    for name in ("grid_import", "grid"):
        if name in net.generators.index:
            return str(net.generators.loc[name, "bus"])
    raise TreeError("no substation generator found")


def line_tree(net) -> tuple[dict[str, tuple[str, str]], list[str]]:
    """Parent map {child: (line_name, parent)} and BFS order from the slack.

    Lines must be added root-oriented (bus0 toward the substation), which both
    builders guarantee; anything else raises TreeError.
    """
    root = slack_bus(net)
    parent: dict[str, tuple[str, str]] = {}
    order: list[str] = [root]
    queue = [root]
    lines = {str(name): (str(net.lines.loc[name, "bus0"]),
                         str(net.lines.loc[name, "bus1"]))
             for name in net.lines.index}
    used: set[str] = set()
    while queue:
        bus = queue.pop(0)
        for lname, (bf, bt) in lines.items():
            if lname in used:
                continue
            if bf == bus and bt not in parent and bt != root:
                parent[bt] = (lname, bus)
                order.append(bt)
                queue.append(bt)
                used.add(lname)
            elif bt == bus and bf not in parent and bf != root:
                raise TreeError(f"line {lname} is not root-oriented")
    if len(parent) + 1 != len(set(list(parent) + [root])):
        raise TreeError("lines do not span a tree")
    if used != set(lines):
        raise TreeError("cycle or disconnected branch among lines")
    return parent, order


def downstream_q_mvar(net, load_shape: np.ndarray,
                      q_loads: dict[str, float]) -> pd.DataFrame:
    """Reactive flow per branch per hour: the downstream reactive load.

    q_flow[line, t] = sum_{buses below line} q_loads[bus] x load_shape[t]
    """
    parent, order = line_tree(net)
    hours = np.arange(len(load_shape))
    q_bus = pd.DataFrame({bus: q_loads.get(bus, 0.0) * load_shape
                          for bus in order}, index=hours)
    subtree = q_bus.copy()
    flows = {}
    for bus in reversed(order[1:]):          # leaves first
        lname, par = parent[bus]
        subtree[par] = subtree[par] + subtree[bus]
        flows[lname] = subtree[bus]
    return pd.DataFrame(flows, index=hours)


def voltage_estimate_pu(net, load_shape: np.ndarray,
                        q_loads: dict[str, float]) -> pd.DataFrame:
    """Estimated per-bus voltage (pu) for every hour; slack fixed at 1.0 pu.

    Negative-gate mutant ``voltage_flat`` replaces the estimate with a flat
    1.0 pu so the band-violation diagnostic must go blind (P2 catches it).
    """
    if config.MUTANT == "voltage_flat":
        return pd.DataFrame(1.0, index=range(len(load_shape)),
                            columns=[str(b) for b in net.buses.index
                                     if net.buses.loc[b, "carrier"] == "AC"])
    parent, order = line_tree(net)
    q_flow = downstream_q_mvar(net, load_shape, q_loads)
    p_flow = net.lines_t.p0.reindex(columns=list(q_flow.columns))
    p_flow.index = q_flow.index
    r = net.lines.r.astype(float)
    x = net.lines.x.astype(float)
    v = pd.DataFrame(1.0, index=q_flow.index, columns=order)
    for bus in order[1:]:
        lname, par = parent[bus]
        drop = (r.loc[lname] * p_flow[lname].to_numpy()
                + x.loc[lname] * q_flow[lname].to_numpy()) / config.V_LL_KV ** 2
        v[bus] = v[par].to_numpy() - drop
    return v


def losses_estimate_mw(net, load_shape: np.ndarray,
                       q_loads: dict[str, float]) -> pd.Series:
    """Estimated technical losses per hour (MW), summed over branches."""
    q_flow = downstream_q_mvar(net, load_shape, q_loads)
    columns = list(q_flow.columns)
    p_flow = net.lines_t.p0.reindex(columns=columns)
    p_flow.index = q_flow.index
    # Name-align the resistances: downstream_q_mvar builds columns in the
    # leaf-first BFS order, while net.lines.r is in component insertion order.
    r = net.lines.r.reindex(columns).astype(float)
    per_branch = (p_flow.to_numpy() ** 2 + q_flow.to_numpy() ** 2) \
        * r.to_numpy()[None, :] / config.V_LL_KV ** 2
    return pd.Series(per_branch.sum(axis=1), index=q_flow.index)


def energy_balance_residual_mw(net) -> pd.Series:
    """Per-hour active-power balance residual over the AC buses (expect ~0).

    Audits exactly the LP's nodal balance rows: generators (with sign), loads
    and the AC-side ends of any links.  The battery bus is excluded - the
    Store's energy ledger (including the free cyclic start level and the link
    conversion losses) is audited separately in opf/scenarios checks.
    """
    gen = net.generators_t.p.reindex(columns=list(net.generators.index))
    sign = net.generators.sign.astype(float).reindex(gen.columns)
    supply = (gen * sign).sum(axis=1)
    demand = net.loads_t.p_set.sum(axis=1)
    ac_buses = set(net.buses.index[net.buses.carrier == "AC"])
    link = pd.Series(0.0, index=gen.index)
    for lname in net.links.index:
        p0 = net.links_t.p0[lname].astype(float)
        eta = float(net.links.loc[lname, "efficiency"])
        bus0 = str(net.links.loc[lname, "bus0"])
        if bus0 in ac_buses:                 # charge: AC side withdraws p0
            link = link - p0
        else:                                # discharge: AC side gains eta*p0
            link = link + eta * p0
    return supply - demand + link
