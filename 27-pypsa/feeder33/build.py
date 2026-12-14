"""Network builders: the 33-bus feeder (per scenario) and tiny hand-case feeders.

Everything is added with the modern PyPSA 1.x API (``n.add("Bus", ...)``,
``n.add("Generator", ...)``, ...); time-varying attributes are assigned on the
``n.<component>_t`` frames.  The LP is the PyPSA transport model obtained with
``n.optimize()``: active power only, branch flows bounded by the assumed
thermal ratings, no impedance and no voltage magnitude in the LP (voltage is a
post-OPF diagnostic; see postprocess.py and the README honesty section).

Modelled per scenario (documented in config.SCENARIOS):
  Bus x33 (12.66 kV, AC)          published buses 1..33
  Line x32 (r, x in ohms)         published branch table, ratings per rule
  Generator grid_import (bus 1)   80 $/MWh, p_nom = GRID_IMPORT_P_NOM, p_min 0
  Generator grid_export (bus 1)   sign = -1 (bounded consumer), p_nom = cap,
                                  marginal cost = -EXPORT_CREDIT (revenue)
  Load per load bus               p_set[t] = P_published x load_shape[t]
  Generator shed_x (load buses)   VOLL tripwire, p_nom = bus peak load
  Generator pv_x / wind_x         p_nom per config fleet x der_scale,
                                  p_max_pu = seeded profile
  BESS (Store + 2 Links at 17)    charge/discharge links with efficiency and
                                  degradation $/MWh; cyclic store (SOC end of
                                  hour 23 = SOC before hour 0, free level)
"""

from __future__ import annotations

import pandas as pd

from feeder33 import config, feeder_data as fd
from feeder33.profiles import ProfileError, validate_profiles  # noqa: F401 (re-export)


class DuplicateNameError(ValueError):
    """Raised when a component name list contains duplicates."""


def validate_unique_names(names: list[str], kind: str) -> None:
    """Reject duplicate component names before they reach PyPSA."""
    seen: set[str] = set()
    for name in names:
        if name in seen:
            raise DuplicateNameError(f"duplicate {kind} name {name!r}")
        seen.add(name)


def _snapshots() -> pd.RangeIndex:
    return pd.RangeIndex(config.N_HOURS, name="hour")


def build_feeder_network(scenario: config.Scenario, profiles: dict[str, object],
                         exclude_branches: tuple[str, ...] = (),
                         load_scale: float = 1.0,
                         der_scale: float | None = None) -> pd.DataFrame | None:
    """Build the 33-bus network for ``scenario``; returns the solved-agnostic net.

    ``exclude_branches``, ``load_scale`` and ``der_scale`` exist for edge-case
    probes and the PV sweep; the nominal study uses the defaults (der_scale
    falls back to the scenario's own value).  Raises TopologyError for a
    non-radial/disconnected table and ProfileError for invalid profiles.
    """
    validate_profiles(profiles)
    branch_list = fd.branches(exclude_branches)
    buses = fd.bus_names()
    fd.build_tree(branch_list, expected_buses=buses)   # radial + connectivity gate
    ratings = fd.branch_ratings_mva()

    import pypsa

    net = pypsa.Network()
    net.set_snapshots(_snapshots())
    net.add("Carrier", ["AC", "grid", "solar", "wind", "load_shed", "battery"])

    validate_unique_names(buses, "bus")
    net.add("Bus", buses, v_nom=config.V_LL_KV, carrier="AC")

    validate_unique_names([br.name for br in branch_list], "line")
    net.add("Line", [br.name for br in branch_list],
            bus0=[br.bus_from for br in branch_list],
            bus1=[br.bus_to for br in branch_list],
            r=[br.r_ohm for br in branch_list],
            x=[br.x_ohm for br in branch_list],
            s_nom=[ratings[br.name] for br in branch_list],
            b=0.0, g=0.0)

    # Substation interchange: import generator + bounded export sink.
    net.add("Generator", "grid_import", bus=config.SLACK_BUS,
            p_nom=config.GRID_IMPORT_P_NOM, p_min_pu=0.0, p_max_pu=1.0,
            marginal_cost=config.GRID_IMPORT_PRICE, carrier="grid")
    net.add("Generator", "grid_export", bus=config.SLACK_BUS, sign=-1.0,
            p_nom=config.EXPORT_CAP_MW, p_min_pu=0.0, p_max_pu=1.0,
            marginal_cost=-config.EXPORT_CREDIT, carrier="grid")

    # Loads: p_set[t, bus] = P_published[bus] x load_shape[t] (MW).
    load_buses = [b for b in buses if b != config.SLACK_BUS]
    p_pub = fd.loads_p_mw()
    validate_unique_names([f"load_{b}" for b in load_buses], "load")
    net.add("Load", [f"load_{b}" for b in load_buses], bus=load_buses, p_set=0.0)
    shape = profiles["load"]
    p_set = pd.DataFrame({f"load_{b}": [p_pub[b] * float(shape[t]) * load_scale
                                        for t in range(config.N_HOURS)]
                          for b in load_buses}, index=net.snapshots)
    net.loads_t.p_set = p_set

    # Value-of-lost-load tripwire at every load bus (expected to stay at zero).
    validate_unique_names([f"shed_{b}" for b in load_buses], "generator")
    net.add("Generator", [f"shed_{b}" for b in load_buses], bus=load_buses,
            p_nom=[p_pub[b] for b in load_buses], p_min_pu=0.0, p_max_pu=1.0,
            marginal_cost=config.VOLL, carrier="load_shed")

    if scenario.has_der:
        scale = scenario.der_scale if der_scale is None else der_scale
        pv_profiles = profiles["solar"]
        pv_buses = list(config.PV_UNITS)
        validate_unique_names([f"pv_{b}" for b in pv_buses], "generator")
        net.add("Generator", [f"pv_{b}" for b in pv_buses], bus=pv_buses,
                p_nom=[config.PV_UNITS[b] * scale for b in pv_buses],
                p_min_pu=0.0, p_max_pu=1.0, marginal_cost=0.0, carrier="solar")
        for b in pv_buses:
            net.generators_t.p_max_pu[f"pv_{b}"] = pv_profiles[b]
        wind_profiles = profiles["wind"]
        wind_buses = list(config.WIND_UNITS)
        validate_unique_names([f"wind_{b}" for b in wind_buses], "generator")
        net.add("Generator", [f"wind_{b}" for b in wind_buses], bus=wind_buses,
                p_nom=[config.WIND_UNITS[b] * scale for b in wind_buses],
                p_min_pu=0.0, p_max_pu=1.0, marginal_cost=0.0, carrier="wind")
        for b in wind_buses:
            net.generators_t.p_max_pu[f"wind_{b}"] = wind_profiles[b]

    if scenario.has_bess and config.MUTANT != "bess_removed":
        add_battery(net, profiles)

    return net


def add_battery(net, profiles: dict[str, object]) -> None:
    """Attach the BESS at BESS_BUS: Store + charge/discharge Links.

    The Store is cyclic over the 24 h horizon (SOC at the end of hour 23 must
    equal the SOC before hour 0; the absolute level is a free variable - a
    repeating-day assumption).  e_initial stays at its default 0 because PyPSA
    ignores a user-set initial level under the cyclic constraint.  Each link
    carries the linear degradation cost (config.BESS_DEGRADATION $/MWh), so
    both charging and discharging throughput are priced.
    """
    batt_bus = f"{config.BESS_BUS}_batt"
    net.add("Bus", batt_bus, v_nom=config.V_LL_KV, carrier="battery")
    net.add("Store", "bess", bus=batt_bus, e_nom=config.BESS_ENERGY_MWH,
            e_cyclic=True, e_min_pu=0.0, e_max_pu=1.0)
    net.add("Link", "bess_ch", bus0=config.BESS_BUS, bus1=batt_bus,
            p_nom=config.BESS_POWER_MW, efficiency=config.BESS_ETA_CH,
            marginal_cost=config.BESS_DEGRADATION)
    net.add("Link", "bess_dis", bus0=batt_bus, bus1=config.BESS_BUS,
            p_nom=config.BESS_POWER_MW, efficiency=config.BESS_ETA_DIS,
            marginal_cost=config.BESS_DEGRADATION)


# ---------------------------------------------------------------------------
# Tiny hand-solvable 2-bus feeder (A = slack, B = load bus) for validation
# ---------------------------------------------------------------------------
def build_twobus(s_nom_mva: float, load_mw: float, snapshots: int = 1,
                 pv_available_mw: float | None = None,
                 pv_must_take: bool = False,
                 q_load_mvar: float = 0.0,
                 with_shed: bool = False, with_export: bool = False,
                 load_shape: tuple[float, ...] | None = None,
                 r_ohm: float = 0.0922, x_ohm: float = 0.0470):
    """Build the 2-bus hand case used by tests and probes.

    Published branch-1 impedance (0.0922 + j0.0470 ohm) so the voltage-drop
    and loss hand checks use real table numbers.  ``load_shape`` repeats a
    normalized shape across snapshots when given; otherwise the load is flat.
    """
    import pypsa

    net = pypsa.Network()
    idx = pd.RangeIndex(snapshots, name="hour")
    net.set_snapshots(idx)
    net.add("Carrier", ["AC", "grid", "solar", "load_shed"])
    net.add("Bus", ["A", "B"], v_nom=config.V_LL_KV, carrier="AC")
    validate_unique_names(["line_AB"], "line")
    net.add("Line", "line_AB", bus0="A", bus1="B", r=r_ohm, x=x_ohm,
            s_nom=s_nom_mva, b=0.0, g=0.0)
    net.add("Generator", "grid", bus="A", p_nom=config.GRID_IMPORT_P_NOM,
            p_min_pu=0.0, marginal_cost=config.GRID_IMPORT_PRICE, carrier="grid")
    if with_export:
        net.add("Generator", "grid_export", bus="A", sign=-1.0,
                p_nom=config.EXPORT_CAP_MW, p_min_pu=0.0,
                marginal_cost=-config.EXPORT_CREDIT, carrier="grid")
    shape = load_shape or tuple([1.0] * snapshots)
    net.add("Load", "load_B", bus="B", p_set=[load_mw * s for s in shape])
    if with_shed:
        net.add("Generator", "shed_B", bus="B", p_nom=max(load_mw, 1.0),
                p_min_pu=0.0, marginal_cost=config.VOLL, carrier="load_shed")
    if pv_available_mw is not None:
        # pv_must_take pins p_min_pu = 1.0 so the PV must be fully absorbed -
        # used by the over-generation edge case that must come out INFEASIBLE.
        net.add("Generator", "pv_B", bus="B", p_nom=pv_available_mw,
                p_min_pu=1.0 if pv_must_take else 0.0, marginal_cost=0.0,
                carrier="solar")
        net.generators_t.p_max_pu["pv_B"] = [1.0] * snapshots
    return net
