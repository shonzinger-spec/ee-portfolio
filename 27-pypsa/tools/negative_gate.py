"""Negative gate: six isolated mutants, one per safeguard, each caught by checks.

Usage:
    python3 tools/negative_gate.py                # parent: baseline + all mutants
    python3 tools/negative_gate.py --probe-all    # one process, all probes
    python3 tools/negative_gate.py --probe P1     # a single probe (debugging)

Each mutant is applied through the FEEDER33_MUTANT environment variable (read
by feeder33.config at import) and runs in a fresh subprocess so mutants cannot
leak into each other; within one subprocess all six probes run in sequence.

Probe outcomes inside a subprocess (printed as "PROBE <name> <status>"):

    ok      safeguard healthy (the expected baseline outcome)
    caught  safeguard detected the mutation      -> counts toward catching
    skipped precondition of another safeguard's territory absent (e.g. the
            BESS is gone, or the profiles are invalid) - not a failure
    crash   unexpected exception                 -> counted separately

A mutant is credited only when its TARGET probe is caught, no other probe is
caught, and nothing crashed (mutants must break exactly one safeguard).
"""

from __future__ import annotations

import math
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from feeder33 import build, config, feeder_data as fd, opf, profiles, scenarios  # noqa: E402
from feeder33.profiles import ProfileError  # noqa: E402

OK, CAUGHT, SKIPPED, CRASH = "ok", "caught", "skipped", "crash"


# ---------------------------------------------------------------------------
# Probes: each asserts one safeguard.  Raising AssertionError = "caught".
# ---------------------------------------------------------------------------
def probe_rating_rule() -> None:
    """P1: thermal ratings use the frozen 1.5x-base rule (design constants
    checked directly, not re-derived, so a relaxed multiplier is caught) and
    the LP respects them (2-bus enforcement spot check)."""
    assert config.RATING_MULTIPLIER == 1.5, "rating multiplier no longer 1.5"
    assert config.RATING_FLOOR_MVA == 1.0, "rating floor no longer 1.0 MVA"
    ratings = fd.branch_ratings_mva()
    flows = fd.branch_flows_at_full_load()
    assert len(ratings) == 32
    for name, (p, q) in flows.items():
        expected = max(config.RATING_FLOOR_MVA,
                       config.RATING_MULTIPLIER * math.hypot(p, q))
        assert abs(ratings[name] - expected) <= 1e-9, name
    net = build.build_twobus(s_nom_mva=0.6, load_mw=1.0, with_shed=True)
    status = opf.solve(net, demand_ok=True)
    assert status.ok
    assert abs(float(net.lines_t.p0["line_AB"].iloc[0])) <= 0.6 + 1e-6


def probe_voltage_diagnostic() -> None:
    """P2: the post-OPF voltage estimate must flag the S0 ANSI-shaped band
    violation (published base case runs near 0.913-0.919 pu at bus 18)."""
    try:
        profs = profiles.build_profiles()
        res = scenarios.run_scenario(config.SCENARIOS["S0"], profs)
    except ProfileError:
        print("profile invalid - territory of the shape probe", file=sys.stderr)
        return                                      # skipped
    assert res.status.ok
    assert res.v_min_pu_estimate < 0.95, (
        f"S0 voltage-band violation not flagged (min {res.v_min_pu_estimate:.4f})")


def probe_bess_relief() -> None:
    """P3: the BESS must reduce the S2 curtailment rate below S1's."""
    try:
        profs = profiles.build_profiles()
        s1 = scenarios.run_scenario(config.SCENARIOS["S1"], profs)
        s2 = scenarios.run_scenario(config.SCENARIOS["S2"], profs)
    except ProfileError:
        print("profile invalid - territory of the shape probe", file=sys.stderr)
        return                                      # skipped
    assert s1.status.ok and s2.status.ok
    assert s2.curtailment_rate < s1.curtailment_rate - 1e-9, (
        f"S2 {s2.curtailment_rate:.4f} not below S1 {s1.curtailment_rate:.4f}")


def probe_degradation_priced() -> None:
    """P4: BESS throughput carries a positive degradation cost in the LP.
    Skips when the BESS is absent (that is another mutant's target)."""
    try:
        profs = profiles.build_profiles()
        net = build.build_feeder_network(config.SCENARIOS["S2"], profs)
    except ProfileError:
        print("profile invalid - territory of the shape probe", file=sys.stderr)
        return                                      # skipped
    if "bess_ch" not in net.links.index:
        return                                      # skipped: BESS removed
    mc = float(net.links.loc["bess_ch", "marginal_cost"])
    assert mc > 0.0 and mc == float(net.links.loc["bess_dis", "marginal_cost"])
    res = scenarios.run_scenario(config.SCENARIOS["S2"], profs)
    assert res.status.ok
    assert res.bess_degradation_cost_usd > 0.5, "BESS throughput is unpriced"


def probe_solar_shape() -> None:
    """P5: solar profiles keep the documented shape - exactly zero at night,
    a clear daytime bell, bounded in [0, 1]."""
    solar = profiles.solar_cf()
    assert set(solar) == set(config.PV_UNITS)
    for bus, arr in solar.items():
        night = list(arr[: profiles.SUNRISE_H]) + list(arr[profiles.SUNSET_H:])
        assert all(v == 0.0 for v in night), f"{bus} nonzero at night"
        assert max(arr) > 0.8, f"{bus} daytime bell too flat"
        assert all(0.0 <= v <= 1.0 for v in arr)


def probe_seed_hygiene() -> None:
    """P6: reported profile seeds stay outside the forbidden 8090-8099 block."""
    assert config.check_seeds() == [], "seed inside the forbidden design block"


PROBES: dict[str, callable] = {
    "P1": probe_rating_rule,
    "P2": probe_voltage_diagnostic,
    "P3": probe_bess_relief,
    "P4": probe_degradation_priced,
    "P5": probe_solar_shape,
    "P6": probe_seed_hygiene,
}

MUTANT_TARGETS: dict[str, str] = {
    "line_limit_relaxed": "P1",
    "voltage_flat": "P2",
    "bess_removed": "P3",
    "degradation_zeroed": "P4",
    "pv_flattened": "P5",
    "seed_forbidden": "P6",
}


def run_all_probes() -> dict[str, str]:
    """Run every probe in-process; returns {probe_name: status}."""
    outcomes: dict[str, str] = {}
    for name, fn in PROBES.items():
        try:
            fn()
            outcomes[name] = OK
        except AssertionError as exc:
            print(f"    ({name} detected: {exc})", file=sys.stderr)
            outcomes[name] = CAUGHT
        except Exception as exc:                     # unexpected -> crash bucket
            print(f"    ({name} crashed: {type(exc).__name__}: {exc})",
                  file=sys.stderr)
            outcomes[name] = CRASH
        print(f"PROBE {name} {outcomes[name]}")
    return outcomes


def probe_all_main() -> int:
    run_all_probes()
    return 0


def run_probe_subprocess(mutant: str) -> dict[str, str] | None:
    """Run all probes in a fresh subprocess; parses PROBE lines, None on crash."""
    env = dict(os.environ)
    env[config.MUTANT_ENV] = mutant
    proc = subprocess.run([sys.executable, str(Path(__file__).resolve()),
                           "--probe-all"], env=env, capture_output=True, text=True)
    outcomes: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0] == "PROBE":
            outcomes[parts[1]] = parts[2]
    if len(outcomes) != len(PROBES):
        return None
    return outcomes


def main() -> int:
    print("IEEE 33-bus PyPSA feeder 27 - negative gate "
          "(each mutant breaks one safeguard)")
    baseline = run_probe_subprocess("")
    if baseline is None or any(s != OK for s in baseline.values()):
        print(f"baseline: FAILING {baseline}")
        return 1
    print("baseline: all probes pass")

    failures: list[str] = []
    for mutant, target in MUTANT_TARGETS.items():
        outcomes = run_probe_subprocess(mutant)
        if outcomes is None:
            print(f"  {mutant:<20} {config.MUTANTS[mutant]:<58} CRASH       "
                  f"probe subprocess failed")
            failures.append(mutant)
            continue
        failing = [n for n, s in outcomes.items() if s == CAUGHT]
        crashed = [n for n, s in outcomes.items() if s == CRASH]
        if crashed:
            status = "CRASH"
            failures.append(mutant)
        elif target in failing and set(failing) == {target}:
            status = "caught"
        elif target in failing:
            status = "OVER-BROKEN"                   # broke more than its target
            failures.append(mutant)
        else:
            status = "NOT CAUGHT"
            failures.append(mutant)
        detail = f"failing: {', '.join(failing)}" if failing else ""
        if crashed:
            detail = (detail + " " if detail else "") + f"crashed: {', '.join(crashed)}"
        print(f"  {mutant:<20} {config.MUTANTS[mutant]:<58} {status:<11} {detail}")

    n = len(MUTANT_TARGETS)
    if failures:
        print(f"{n - len(failures)}/{n} mutants caught cleanly")
        return 1
    print(f"{n}/{n} mutants caught")
    return 0


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--probe-all":
        raise SystemExit(probe_all_main())
    if len(sys.argv) >= 3 and sys.argv[1] == "--probe":
        PROBES[sys.argv[2]]()
        raise SystemExit(0)
    raise SystemExit(main())
