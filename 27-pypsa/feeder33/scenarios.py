"""Scenario runners: S0..S3, the PV-capacity sweep and the replay check.

S3 sizing (deterministic two-pass rule, documented):
  1. k1 = S3_AVAILABLE_MULTIPLE x load_energy / available_energy(S1 fleet)
     so the fleet's available renewable energy starts 1.75x the load energy;
  2. solve; if the achieved renewable penetration (generation / load energy)
     is still below 1.0, rescale once by
        k2 = min(S3_K_MAX, k1 x S3_PASS2_FACTOR x load_energy / generation_1)
     and solve again.  The final k and both pass results are reported.
Curtailment absorbs the surplus that the 2 MW export cap and the branch
ratings cannot carry, which is exactly the engineering story of a 100 %
penetration target on a small radial feeder.
"""

from __future__ import annotations

from feeder33 import config
from feeder33.build import build_feeder_network
from feeder33.feeder_data import PUBLISHED_TOTAL_LOAD_MW
from feeder33.opf import ScenarioResult, extract_result, solve


def available_renewable_mwh(profiles: dict[str, object], scale: float) -> float:
    """MWh available from the S1 PV/wind fleet at multiplier ``scale``."""
    total = 0.0
    for bus, p_nom in config.PV_UNITS.items():
        total += float(profiles["solar"][bus].sum()) * p_nom * scale
    for bus, p_nom in config.WIND_UNITS.items():
        total += float(profiles["wind"][bus].sum()) * p_nom * scale
    return total


def run_scenario(scenario: config.Scenario, profiles: dict[str, object],
                 der_scale: float | None = None,
                 demand_ok: bool = True) -> ScenarioResult:
    """Build, solve and extract one scenario; raises on failure by default."""
    scale = scenario.der_scale if der_scale is None else der_scale
    net = build_feeder_network(scenario, profiles, der_scale=scale)
    status = solve(net, demand_ok=demand_ok)
    return extract_result(net, status, scenario.name, profiles, der_scale=scale)


def run_s3(profiles: dict[str, object]) -> tuple[ScenarioResult, dict[str, float]]:
    """S3 with the deterministic two-pass penetration sizing rule."""
    s3 = config.SCENARIOS["S3"]
    load_mwh = float(PUBLISHED_TOTAL_LOAD_MW) * float(profiles["load"].sum())
    k1 = config.S3_AVAILABLE_MULTIPLE * load_mwh / available_renewable_mwh(profiles, 1.0)
    res = run_scenario(s3, profiles, der_scale=k1)
    passes = {"k1": k1, "penetration_1": res.renewable_penetration_frac}
    if res.status.ok and res.renewable_penetration_frac < 1.0:
        gen1 = res.renewable_penetration_frac * load_mwh
        k2 = min(config.S3_K_MAX,
                 k1 * config.S3_PASS2_FACTOR * load_mwh / gen1)
        res = run_scenario(s3, profiles, der_scale=k2)
        passes["k2"] = k2
        passes["penetration_2"] = res.renewable_penetration_frac
    passes["k_used"] = res.der_scale
    return res, passes


def pv_sweep(profiles: dict[str, object], with_bess: bool = False
             ) -> list[tuple[float, float]]:
    """Curtailment rate vs PV fleet multiplier (S1 fleet, optional BESS)."""
    scen = config.Scenario("sweep", "PV sweep", has_der=True, has_bess=with_bess)
    out = []
    for m in config.SWEEP_MULTIPLIERS:
        res = run_scenario(scen, profiles, der_scale=m)
        out.append((m, res.curtailment_rate))
    return out


def replay_s1(profiles: dict[str, object]) -> tuple[ScenarioResult, ScenarioResult]:
    """Build and solve S1 twice from scratch; used for the determinism check."""
    s1 = config.SCENARIOS["S1"]
    return run_scenario(s1, profiles), run_scenario(s1, profiles)
