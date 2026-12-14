"""Published IEEE 33-bus radial distribution feeder data (Baran & Wu 1989).

Source (hardcoded from the published tables, SI units):

    M. E. Baran and F. F. Wu, "Network reconfiguration in distribution
    systems for loss reduction and load balancing," IEEE Transactions on
    Power Delivery, vol. 4, no. 2, pp. 1401-1407, Apr. 1989.

  - nominal voltage 12.66 kV, bus 1 is the substation slack (1.0 pu),
  - 33 buses, 32 radial branches; 5 normally-open tie switches
    (8-21, 9-15, 12-22, 18-33, 25-29) are NOT modeled (feeder stays radial),
  - branch resistances/reactances in ohms, loads in kW / kvar,
  - published totals: 3715 kW and 2300 kvar; published base-case (100 % load,
    AC power flow) result: minimum voltage 0.9131 pu at bus 18.  Common
    reproductions put base-case losses near 203 kW; this project uses that
    value only as narrative context, not as a check.

The five tie switches and any shunt compensation are out of scope: this study
models the radial feeder as published.  The benchmark provides no line
ampacities, so thermal ratings follow the documented rule in config.py.
"""

from __future__ import annotations

from dataclasses import dataclass

from feeder33 import config

CITATION = (
    "M. E. Baran and F. F. Wu, 'Network reconfiguration in distribution systems "
    "for loss reduction and load balancing,' IEEE Trans. Power Delivery, "
    "vol. 4, no. 2, pp. 1401-1407, Apr. 1989 (IEEE 33-bus radial distribution "
    "feeder, 12.66 kV, 33 buses, 32 branches, 3715 kW / 2300 kvar)."
)

PUBLISHED_V_MIN_PU: float = 0.9131   # at bus 18, AC base case (from the paper)
PUBLISHED_TOTAL_LOAD_MW: float = 3.715
PUBLISHED_TOTAL_REACTIVE_MVAR: float = 2.300


@dataclass(frozen=True)
class Branch:
    """One radial branch of the published table (from = side toward bus 1)."""

    name: str
    bus_from: str
    bus_to: str
    r_ohm: float
    x_ohm: float


# Published branch table: (branch number, from-bus, to-bus, R [ohm], X [ohm]).
_PUBLISHED_BRANCHES: tuple[tuple[int, int, int, float, float], ...] = (
    (1, 1, 2, 0.0922, 0.0470), (2, 2, 3, 0.4930, 0.2511),
    (3, 3, 4, 0.3660, 0.1864), (4, 4, 5, 0.3811, 0.1941),
    (5, 5, 6, 0.8190, 0.7070), (6, 6, 7, 0.1872, 0.6188),
    (7, 7, 8, 0.7114, 0.2351), (8, 8, 9, 1.0300, 0.7400),
    (9, 9, 10, 1.0440, 0.7400), (10, 10, 11, 0.1966, 0.0650),
    (11, 11, 12, 0.3744, 0.1238), (12, 12, 13, 1.4680, 1.1550),
    (13, 13, 14, 0.5416, 0.7129), (14, 14, 15, 0.5910, 0.3260),
    (15, 15, 16, 0.7463, 0.2189), (16, 16, 17, 1.2050, 0.4234),
    (17, 17, 18, 2.0810, 0.7323), (18, 2, 19, 0.1640, 0.1565),
    (19, 19, 20, 1.5042, 1.3554), (20, 20, 21, 0.4095, 0.4784),
    (21, 21, 22, 0.7089, 0.9373), (22, 3, 23, 0.4512, 0.3083),
    (23, 23, 24, 0.8980, 0.7091), (24, 24, 25, 0.8960, 0.7011),
    (25, 6, 26, 0.2030, 0.1034), (26, 26, 27, 0.2842, 0.1447),
    (27, 27, 28, 1.0590, 0.9337), (28, 28, 29, 0.8042, 0.7006),
    (29, 29, 30, 0.5075, 0.2585), (30, 30, 31, 0.9744, 0.9630),
    (31, 31, 32, 0.3105, 0.3619), (32, 8, 33, 1.7114, 1.2351),
)

# Published load table: bus -> (P [kW], Q [kvar]); bus 1 is the substation.
_PUBLISHED_LOADS: tuple[tuple[int, float, float], ...] = (
    (2, 100.0, 60.0), (3, 90.0, 40.0), (4, 120.0, 80.0), (5, 60.0, 30.0),
    (6, 60.0, 20.0), (7, 200.0, 100.0), (8, 200.0, 100.0), (9, 60.0, 20.0),
    (10, 60.0, 20.0), (11, 45.0, 30.0), (12, 60.0, 35.0), (13, 60.0, 35.0),
    (14, 120.0, 80.0), (15, 60.0, 10.0), (16, 60.0, 20.0), (17, 60.0, 20.0),
    (18, 90.0, 40.0), (19, 90.0, 40.0), (20, 90.0, 40.0), (21, 90.0, 40.0),
    (22, 90.0, 40.0), (23, 90.0, 50.0), (24, 420.0, 200.0), (25, 420.0, 200.0),
    (26, 60.0, 25.0), (27, 60.0, 25.0), (28, 60.0, 20.0), (29, 120.0, 70.0),
    (30, 200.0, 600.0), (31, 150.0, 70.0), (32, 210.0, 100.0), (33, 60.0, 40.0),
)


class TopologyError(ValueError):
    """Raised when the branch table is not a single radial tree over the buses."""


def bus_names() -> list[str]:
    """All 33 bus names, bus_01 .. bus_33 (published numbering)."""
    return [f"bus_{i:02d}" for i in range(1, 34)]


def branches(exclude: tuple[str, ...] = ()) -> list[Branch]:
    """Published branches as Branch records, optionally excluding some.

    ``exclude`` exists only for tests/edge probes that must build a
    deliberately disconnected network; the published feeder itself is radial.
    """
    out = []
    for num, bf, bt, r, x in _PUBLISHED_BRANCHES:
        name = f"br_{num:02d}_{bf:02d}_{bt:02d}"
        if name in exclude or f"{bf:02d}-{bt:02d}" in exclude:
            continue
        out.append(Branch(name, f"bus_{bf:02d}", f"bus_{bt:02d}", r, x))
    return out


def loads_p_mw() -> dict[str, float]:
    """Published active loads per bus in MW (bus 1 has none)."""
    return {f"bus_{b:02d}": kw / 1000.0 for b, kw, _ in _PUBLISHED_LOADS}


def loads_q_mvar() -> dict[str, float]:
    """Published reactive loads per bus in MVAr (bus 1 has none)."""
    return {f"bus_{b:02d}": kvar / 1000.0 for b, _, kvar in _PUBLISHED_LOADS}


def total_loads() -> tuple[float, float]:
    """Published totals (MW, MVAr) - must equal 3.715 / 2.300."""
    p = sum(kw for _, kw, _ in _PUBLISHED_LOADS) / 1000.0
    q = sum(kvar for _, _, kvar in _PUBLISHED_LOADS) / 1000.0
    return p, q


# ---------------------------------------------------------------------------
# Radial-tree utilities (no networkx dependency: the feeder is a tree)
# ---------------------------------------------------------------------------
def build_tree(branch_list: list[Branch], expected_buses: list[str] | None = None):
    """Validate that ``branch_list`` forms one radial tree rooted at bus 1.

    Returns (parent, children, order):
      parent  : bus -> (branch, parent_bus) for every non-root bus
      children: bus -> list[(branch, child_bus)]
      order   : buses in breadth-first order from the slack (order[0] = bus_01)
    Raises TopologyError on duplicate branches, cycles, multiple parents,
    missing or extra buses, or a disconnected component.
    """
    root = config.SLACK_BUS
    bus_set = {root}
    children: dict[str, list[tuple[Branch, str]]] = {b: [] for b in bus_set}
    seen_branch = set()
    # Grow the tree breadth-first so every branch must attach to a known bus.
    pending = list(branch_list)
    while pending:
        progressed = False
        remaining = []
        for br in pending:
            if br.name in seen_branch:
                raise TopologyError(f"duplicate branch name {br.name}")
            if br.bus_from in bus_set and br.bus_to not in bus_set:
                bus_set.add(br.bus_to)
                children.setdefault(br.bus_from, []).append((br, br.bus_to))
                seen_branch.add(br.name)
                progressed = True
            elif br.bus_to in bus_set and br.bus_from not in bus_set:
                # Table orientation is root->leaf; a flipped branch is still
                # topology-fine but would break the orientation assumptions.
                raise TopologyError(
                    f"branch {br.name} points leaf->root; table must be root-oriented")
            else:
                remaining.append(br)
        if not progressed:
            disconnected = {b for br in remaining for b in (br.bus_from, br.bus_to)}
            raise TopologyError(
                f"branches not reachable from {root}: {sorted(disconnected)[:6]} ...")
        pending = remaining
    if expected_buses is not None and bus_set != set(expected_buses):
        missing = sorted(set(expected_buses) - bus_set)
        extra = sorted(bus_set - set(expected_buses))
        raise TopologyError(f"bus set mismatch; missing={missing} extra={extra}")
    parent: dict[str, tuple[Branch, str]] = {}
    order: list[str] = [root]
    queue = [root]
    while queue:
        bus = queue.pop(0)
        for br, child in children.get(bus, []):
            parent[child] = (br, bus)
            order.append(child)
            queue.append(child)
    return parent, children, order


def downstream_buses(order: list[str], parent: dict[str, tuple[Branch, str]],
                     bus: str) -> set[str]:
    """All buses strictly below ``bus`` in the radial tree (excluding itself)."""
    out = set()
    stack = [bus]
    while stack:
        cur = stack.pop()
        for child in [c for c, (br, p) in parent.items() if p == cur]:
            out.add(child)
            stack.append(child)
    return out


def branch_flows_at_full_load() -> dict[str, tuple[float, float]]:
    """Active/reactive flow per branch at 100 % published load (transport model).

    For a radial, lossless feeder the active-power flow on a branch is exactly
    the sum of the downstream loads (Kirchhoff; the LP transport model shares
    this property at every hour).  Returns {branch_name: (P_MW, Q_MVAr)}.
    """
    parent, _children, order = build_tree(branches())
    p_load, q_load = loads_p_mw(), loads_q_mvar()
    subtree_p = {b: p_load.get(b, 0.0) for b in order}
    subtree_q = {b: q_load.get(b, 0.0) for b in order}
    flows: dict[str, tuple[float, float]] = {}
    for bus in reversed(order[1:]):          # leaves first
        br, par = parent[bus]
        subtree_p[par] += subtree_p[bus]
        subtree_q[par] += subtree_q[bus]
        flows[br.name] = (subtree_p[bus], subtree_q[bus])
    return flows


def branch_ratings_mva() -> dict[str, float]:
    """Assumed thermal ratings: max(floor, multiplier x base-case apparent flow)."""
    mult, floor = config.RATING_MULTIPLIER, config.RATING_FLOOR_MVA
    return {name: max(floor, mult * (p * p + q * q) ** 0.5)
            for name, (p, q) in branch_flows_at_full_load().items()}
