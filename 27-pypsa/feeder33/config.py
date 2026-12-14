"""Frozen configuration for the 27-pypsa IEEE 33-bus feeder study (Prompt 11).

Every constant used by the OPF scenarios, profiles, ratings and the BESS model
is defined here so that ``main.py``'s configuration header, the tests and the
negative gate all read the same numbers.

Seeds: profile noise seeds must stay outside the design block 8090-8099
(same discipline as the sibling projects); check_seeds() enforces this.

Mutant hook: the negative gate re-execs this package with FEEDER33_MUTANT set
to one of the MUTANTS keys.  Each mutant changes exactly one safeguard and is
applied here at import time, so probes and scenarios see a consistently
mutated world.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Network / physics constants
# ---------------------------------------------------------------------------
V_LL_KV: float = 12.66            # published Baran & Wu nominal line-line voltage (kV)
N_HOURS: int = 24                 # 24-hour horizon, 1 h resolution
SLACK_BUS: str = "bus_01"         # substation bus (published bus 1)

# Substation interchange (documented assumptions, not published data):
GRID_IMPORT_P_NOM: float = 10.0  # MW substation import capacity (~2.7x peak load)
GRID_IMPORT_PRICE: float = 80.0   # $/MWh import from the transmission system
EXPORT_CREDIT: float = 40.0       # $/MWh credited for reverse power flow
EXPORT_CAP_MW: float = 2.0        # MW reverse-power limit at the substation
VOLL: float = 5000.0              # $/MWh value of lost load (shed tripwire)

# Line thermal ratings (the benchmark publishes no ampacities): assumed rule
#   s_nom[branch] = max(RATING_FLOOR_MVA, RATING_MULTIPLIER * S_base_case)
# where S_base_case is the branch's published base-case apparent flow at 100 %
# load through the radial tree.  Transport-model line limits act on active
# power (MW) in the LP; see README for the honest limitation discussion.
RATING_MULTIPLIER: float = 1.5
RATING_FLOOR_MVA: float = 1.0

# Battery energy storage (sited at bus 17, see README): two Links + one Store.
BESS_BUS: str = "bus_17"
BESS_POWER_MW: float = 1.0        # charge and discharge link rating (MW)
BESS_ENERGY_MWH: float = 3.0      # store energy capacity (MWh)
BESS_ETA_CH: float = 0.95         # charging efficiency (AC side -> stored)
BESS_ETA_DIS: float = 0.95        # discharging efficiency (stored -> AC side)
BESS_DEGRADATION: float = 10.0    # $/MWh throughput on each link (linear proxy)

# ---------------------------------------------------------------------------
# Profile seeds (design block 8090-8099 is forbidden)
# ---------------------------------------------------------------------------
SEED_SOLAR: int = 8130
SEED_WIND: int = 8131
FORBIDDEN_SEED_RANGE: tuple[int, int] = (8090, 8099)

# ---------------------------------------------------------------------------
# DER fleet (documented illustrative siting across laterals; MW per unit)
# ---------------------------------------------------------------------------
PV_UNITS: dict[str, float] = {
    "bus_11": 1.0, "bus_14": 1.0, "bus_17": 0.8,
    "bus_18": 0.8, "bus_25": 0.7, "bus_31": 0.7,
}   # 5.0 MW total
WIND_UNITS: dict[str, float] = {"bus_07": 0.4, "bus_22": 0.4, "bus_30": 0.4}  # 1.2 MW

# S3 sizing: scale the S1 PV/wind fleet so available renewable energy is
# S3_AVAILABLE_MULTIPLE x the 24 h load energy; if the achieved penetration
# still misses 1.0 the scenarios module rescales once by S3_PASS2_FACTOR.
S3_AVAILABLE_MULTIPLE: float = 1.75
S3_PASS2_FACTOR: float = 1.06
S3_K_MAX: float = 3.0

# PV capacity sweep multipliers applied to the S1 fleet (curtailment curve).
SWEEP_MULTIPLIERS: tuple[float, ...] = (0.5, 1.0, 1.5, 2.0)

# Numeric tolerances for checks (LP results; HiGHS default feasibility 1e-7).
TOL_BALANCE_MW: float = 1e-6
TOL_FLOW_MW: float = 1e-6
TOL_PRICE: float = 1e-6


@dataclass(frozen=True)
class Scenario:
    """One OPF scenario definition.

    has_der      -> PV + wind fleet added (S1 fleet, optionally scaled)
    has_bess     -> battery (store + two links) added at BESS_BUS
    der_scale    -> multiplier applied to every PV/wind unit (S3 > 1)
    """

    name: str
    description: str
    has_der: bool = False
    has_bess: bool = False
    der_scale: float = 1.0


SCENARIOS: dict[str, Scenario] = {
    "S0": Scenario("S0", "baseline: grid supply only, no DER, no BESS"),
    "S1": Scenario("S1", "high-DER: S1 PV/wind fleet, no BESS", has_der=True),
    "S2": Scenario("S2", "high-DER + BESS: S1 fleet plus 1 MW / 3 MWh battery",
                   has_der=True, has_bess=True),
    "S3": Scenario("S3", "100% renewable-penetration target: fleet scaled, BESS kept",
                   has_der=True, has_bess=True),
}

# ---------------------------------------------------------------------------
# Mutant hook (negative gate only; nominal run leaves FEEDER33_MUTANT unset)
# ---------------------------------------------------------------------------
MUTANT_ENV: str = "FEEDER33_MUTANT"

MUTANTS: dict[str, str] = {
    "line_limit_relaxed": "line rating multiplier 1.5 -> 15.0 (thermal limits never bind)",
    "voltage_flat": "post-OPF voltage estimate flattened to 1.0 pu (band diagnostic blind)",
    "bess_removed": "BESS components dropped from S2/S3 (curtailment relief gone)",
    "degradation_zeroed": "BESS degradation cost 10 -> 0 $/MWh (throughput unpriced)",
    "pv_flattened": "solar profile flattened to a constant 0.45 (shape safeguard blind)",
    "seed_forbidden": "profile seeds moved into the forbidden 8090-8099 block",
}

MUTANT: str = os.environ.get(MUTANT_ENV, "")
if MUTANT:
    if MUTANT not in MUTANTS:
        raise ValueError(f"unknown mutant {MUTANT!r}; known: {sorted(MUTANTS)}")
    if MUTANT == "line_limit_relaxed":
        RATING_MULTIPLIER = 15.0
    elif MUTANT == "degradation_zeroed":
        BESS_DEGRADATION = 0.0
    elif MUTANT == "seed_forbidden":
        SEED_SOLAR = 8095
        SEED_WIND = 8096
    # voltage_flat / bess_removed / pv_flattened are applied where the target
    # lives (postprocess.voltage_estimate / build.add_battery / profiles.solar).


def check_seeds() -> list[str]:
    """Return the list of configured seeds that fall inside the forbidden block."""
    lo, hi = FORBIDDEN_SEED_RANGE
    return [name for name in ("SEED_SOLAR", "SEED_WIND")
            if lo <= int(globals()[name]) <= hi]


def active_mutant() -> str:
    """Name of the active mutant ("" for nominal runs)."""
    return MUTANT
