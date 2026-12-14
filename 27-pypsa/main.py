#!/usr/bin/env python3
"""Prompt 11 validation driver: PyPSA study of the IEEE 33-bus radial feeder.

Run from this directory with ``python3 main.py``.  All constants, scenario
definitions and seeds are frozen in feeder33/config.py and printed in the
configuration header below.  Seeds 8090-8099 are forbidden and unused.

Everything is simulated, open source, on published benchmark data (Baran &
Wu 1989).  No real grid, no hardware, no compliance claim.  The OPF is the
linear transport model: active-power balance, thermal line limits, generator
limits and BESS dynamics are enforced; voltage magnitudes and reactive flows
are NOT in the LP and are reported as documented post-OPF estimates only.
"""

from __future__ import annotations

import importlib.metadata as md
import platform
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from feeder33 import config, feeder_data as fd, opf, profiles, scenarios  # noqa: E402
from feeder33.build import DuplicateNameError, build_twobus  # noqa: E402
from feeder33.feeder_data import TopologyError  # noqa: E402
from feeder33.profiles import ProfileError  # noqa: E402

IMG_DIR = Path("docs/img")
CHECKS: list[tuple[str, str, bool]] = []


def check(cid: str, name: str, ok: bool, detail: str = "") -> bool:
    """Record and print one PASS/FAIL check line."""
    label = f"  {cid} {name:<44}" if cid else "  "
    line = f"{label} {detail} " if detail else label
    print(f"{line}{'PASS' if ok else 'FAIL'}")
    CHECKS.append((cid, name, bool(ok)))
    return bool(ok)


def metric(name: str, value) -> None:
    print(f"METRIC {name} {value}")


def f6(value) -> str:
    return f"{float(value):.6g}"


def version_header() -> str:
    pkgs = ["numpy", "scipy", "matplotlib", "pypsa", "pandas", "highspy",
            "linopy", "pytest"]
    versions = ", ".join(f"{p} {md.version(p)}" for p in pkgs)
    return f"Python {platform.python_version()}, {versions}"


# ---------------------------------------------------------------------------
# figures
# ---------------------------------------------------------------------------
def fig_dispatch_stack(s2) -> None:
    hours = np.arange(config.N_HOURS)
    gen = s2.dispatch["gen_p_mw"]
    links = s2.dispatch["link_p0_mw"]
    pv = sum(gen[f"pv_{b}"] for b in config.PV_UNITS)
    wind = sum(gen[f"wind_{b}"] for b in config.WIND_UNITS)
    grid = gen["grid_import"].clip(lower=0.0)
    bess_dis = links["bess_dis"] * config.BESS_ETA_DIS      # AC side
    bess_ch = links["bess_ch"]                               # AC side draw
    export = gen["grid_export"]                              # sign=-1 sink
    # load reconstructed from the (lossless) AC-side balance:
    # load = pv + wind + grid_import + bess_dis - bess_ch - export
    load = pv + wind + grid + bess_dis - bess_ch - export

    fig, ax = plt.subplots(figsize=(9, 4.8))
    bottom = np.zeros(config.N_HOURS)
    for series, label, color in (
            (pv.to_numpy(), "solar PV", "#f5c542"),
            (wind.to_numpy(), "wind", "#7fb3d5"),
            (grid.to_numpy(), "grid import", "#5d6d7e"),
            (bess_dis.to_numpy(), "BESS discharge", "#82e0aa")):
        ax.bar(hours, series, bottom=bottom, label=label, color=color, width=0.8)
        bottom += series
    neg = -(bess_ch + export).to_numpy()
    ax.bar(hours, neg, label="BESS charge + export", color="#b03a2e", width=0.8)
    ax.plot(hours, load.to_numpy(), "k-o", ms=3, label="feeder load")
    ax.axhline(0.0, color="k", lw=0.6)
    ax.set_xlabel("hour")
    ax.set_ylabel("MW")
    ax.set_title("S2 high-DER + BESS: 24 h dispatch stack (LP result)")
    ax.legend(ncol=3, fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(IMG_DIR / "dispatch_stack_s2.png", dpi=140)
    plt.close(fig)


def fig_lmp_curve(s1, s3) -> None:
    buses = list(s1.lmp_per_mwh.columns)
    xs = np.arange(1, len(buses) + 1)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), sharey=True)
    for ax, hour, title in ((axes[0], 12, "hour 12 (midday, congested)"),
                            (axes[1], 20, "hour 20 (evening peak)")):
        ax.plot(xs, s1.lmp_per_mwh.iloc[hour].to_numpy(), "o-", ms=3,
                label="S1 high-DER")
        ax.plot(xs, s3.lmp_per_mwh.iloc[hour].to_numpy(), "s--", ms=3,
                label="S3 100% target")
        ax.set_xticks([1, 9, 18, 25, 33])
        ax.set_xlabel("bus number (published numbering)")
        ax.set_title(title, fontsize=10)
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("lmp_per_mwh [$/MWh]")
    axes[0].legend(fontsize=8)
    fig.suptitle("Locational marginal prices across the radial feeder", y=1.0)
    fig.tight_layout()
    fig.savefig(IMG_DIR / "lmp_curve.png", dpi=140)
    plt.close(fig)


def fig_curtailment_vs_pv(sweep_plain, sweep_bess) -> None:
    pv_fleet_mw = sum(config.PV_UNITS.values())
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    ax.plot([m * pv_fleet_mw for m, _ in sweep_plain],
            [r for _, r in sweep_plain], "o-", label="without BESS (S1 fleet)")
    ax.plot([m * pv_fleet_mw for m, _ in sweep_bess],
            [r for _, r in sweep_bess], "s--", label="with BESS (S2 fleet)")
    ax.set_xlabel("installed solar PV [MW]")
    ax.set_ylabel("curtailment_rate [1]")
    ax.set_title("Renewable curtailment rate vs installed PV (24 h)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(IMG_DIR / "curtailment_vs_pv.png", dpi=140)
    plt.close(fig)


def fig_voltage_band(s0, s2, s3) -> None:
    xs = np.arange(1, 34)
    fig, ax = plt.subplots(figsize=(9, 4.4))
    for res, label, marker in ((s0, "S0 baseline", "o-"),
                               (s2, "S2 high-DER + BESS", "s--"),
                               (s3, "S3 100% target", "^:")):
        ax.plot(xs, res.v_estimate_at_peak.reindex(fd.bus_names()).to_numpy(),
                marker, ms=3, label=label)
    ax.axhline(0.95, color="r", ls="--", lw=0.8, label="0.95 pu band (ANSI C84.1 shape)")
    ax.axhline(1.05, color="r", ls="--", lw=0.8)
    ax.set_xticks([1, 9, 18, 25, 33])
    ax.set_xlabel("bus number (published numbering)")
    ax.set_ylabel("estimated voltage [pu]")
    ax.set_title("Post-OPF dist-flow voltage estimate at the evening peak hour")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, loc="lower left")
    fig.tight_layout()
    fig.savefig(IMG_DIR / "voltage_band.png", dpi=140)
    plt.close(fig)


# ---------------------------------------------------------------------------
def main() -> int:
    print("IEEE 33-bus radial feeder renewable OPF study 27 - main.py "
          "(simulated, open source; no real grid, no compliance claim)")
    print("Configuration")
    print(f"  benchmark: {fd.CITATION}")
    print(f"  horizon: {config.N_HOURS} h x 1 h; slack {config.SLACK_BUS} at "
          f"{config.V_LL_KV} kV; published V_min reference "
          f"{fd.PUBLISHED_V_MIN_PU} pu @ bus 18")
    print(f"  line ratings: assumed s_nom = max({config.RATING_FLOOR_MVA} MVA, "
          f"{config.RATING_MULTIPLIER} x base-case apparent flow); benchmark "
          f"publishes no ampacities")
    print(f"  substation: import {config.GRID_IMPORT_P_NOM} MW @ "
          f"{config.GRID_IMPORT_PRICE} $/MWh; export credit "
          f"{config.EXPORT_CREDIT} $/MWh capped at {config.EXPORT_CAP_MW} MW; "
          f"VOLL {config.VOLL} $/MWh")
    print(f"  DER fleet S1: PV {sum(config.PV_UNITS.values())} MW at "
          f"{sorted(config.PV_UNITS)}; wind {sum(config.WIND_UNITS.values())} MW "
          f"at {sorted(config.WIND_UNITS)}")
    print(f"  BESS: {config.BESS_POWER_MW} MW / {config.BESS_ENERGY_MWH} MWh at "
          f"{config.BESS_BUS}, eta {config.BESS_ETA_CH}/{config.BESS_ETA_DIS}, "
          f"degradation {config.BESS_DEGRADATION} $/MWh throughput, cyclic day")
    print(f"  S3 sizing: available = {config.S3_AVAILABLE_MULTIPLE} x load energy, "
          f"one rescale pass x{config.S3_PASS2_FACTOR} if penetration < 1, "
          f"k <= {config.S3_K_MAX}")
    print(f"  sweep multipliers: {config.SWEEP_MULTIPLIERS}")
    print(f"  seeds: solar {config.SEED_SOLAR}, wind {config.SEED_WIND}; "
          f"design seeds {config.FORBIDDEN_SEED_RANGE[0]}-"
          f"{config.FORBIDDEN_SEED_RANGE[1]} forbidden and unused")
    for name, scen in config.SCENARIOS.items():
        print(f"  scenario {name}: {scen.description}")

    IMG_DIR.mkdir(parents=True, exist_ok=True)
    profs = profiles.build_profiles()
    shape = np.asarray(profs["load"])
    peak_hour = int(np.argmax(shape))

    # ---- data / model integrity -------------------------------------------
    p_tot, q_tot = fd.total_loads()
    ok = check("C01", "published table integrity",
               p_tot == 3.715 and q_tot == 2.300 and len(fd.bus_names()) == 33
               and len(fd.branches()) == 32,
               f"sum 3715 kW / 2300 kvar, 33 buses, 32 branches")
    metric("published_total_load_mw", f6(p_tot))
    metric("published_total_reactive_mvar", f6(q_tot))

    try:
        fd.build_tree(fd.branches(), expected_buses=fd.bus_names())
        topo_ok = True
    except TopologyError:
        topo_ok = False
    check("C02", "radial topology and connectivity", topo_ok,
          "single tree rooted at bus 1, 32 branches span 33 buses")
    metric("branch_count", len(fd.branches()))

    ratings = fd.branch_ratings_mva()
    flows = fd.branch_flows_at_full_load()
    rule_ok = all(abs(ratings[n] - max(config.RATING_FLOOR_MVA,
                                       config.RATING_MULTIPLIER
                                       * (p * p + q * q) ** 0.5)) <= 1e-9
                  for n, (p, q) in flows.items())
    check("C03", "assumed rating rule applied", rule_ok,
          f"s_nom in [{min(ratings.values()):.3f}, {max(ratings.values()):.3f}] MVA")
    metric("rating_min_mva", f6(min(ratings.values())))
    metric("rating_max_mva", f6(max(ratings.values())))

    solar_day_max = max(float(np.asarray(a).max()) for a in profs["solar"].values())
    wind_mean = float(np.mean([np.asarray(a).mean() for a in profs["wind"].values()]))
    ok = check("C04", "profile shapes and validation",
               shape[peak_hour] == 1.0 and solar_day_max > 0.8
               and all(np.asarray(a)[:6].sum() == 0 for a in profs["solar"].values()),
               f"load peak 1.00 @ h{peak_hour}; solar night zero, day max "
               f"{solar_day_max:.3f}; wind mean {wind_mean:.3f}")
    metric("solar_peak_cf", f6(solar_day_max))
    metric("wind_mean_cf", f6(wind_mean))
    metric("load_peak_hour", peak_hour)

    forbidden = config.check_seeds()
    check("C05", "seed hygiene", not forbidden,
          "profile seeds outside forbidden block 8090-8099")
    metric("forbidden_seed_count", len(forbidden))

    # ---- S0 baseline --------------------------------------------------------
    s0 = scenarios.run_scenario(config.SCENARIOS["S0"], profs)
    check("C06", "S0 baseline solves and serves all load",
          s0.status.ok and s0.unserved_energy_mwh < 1e-9
          and s0.curtailment_rate < 1e-12 and s0.import_mwh > 0,
          f"cost {s0.status.objective_usd:.2f} USD, import "
          f"{s0.import_mwh:.2f} MWh, no DER")
    metric("s0_total_cost_usd", f6(s0.status.objective_usd))
    metric("s0_import_mwh", f6(s0.import_mwh))

    check("C07", "S0 LP energy balance audit",
          s0.max_balance_residual_mw < config.TOL_BALANCE_MW,
          f"max |residual| {s0.max_balance_residual_mw:.2e} MW")
    metric("s0_max_balance_residual_mw", f"{s0.max_balance_residual_mw:.2e}")

    p0 = s0.dispatch["line_p0_mw"]["br_01_01_02"].to_numpy()
    trunk_err = float(np.abs(p0 - fd.PUBLISHED_TOTAL_LOAD_MW * shape).max())
    check("C08", "S0 radial trunk flow identity", trunk_err < 1e-6,
          "branch 1 flow == total published load each hour (lossless radial)")
    metric("s0_trunk_identity_max_err_mw", f"{trunk_err:.2e}")

    llf0 = float(s0.line_loading_frac.to_numpy().max())
    check("C09", "S0 thermal loading with headroom", 0.0 < llf0 < 0.99,
          f"max line_loading_frac {llf0:.3f} (1.5x rating rule)")
    metric("s0_max_line_loading_frac", f6(llf0))

    v18_hand = 0.918964   # hand sum over path 1-2-...-18, see README
    v_err = abs(s0.v_min_pu_estimate - v18_hand)
    check("C10", "S0 voltage estimate vs hand and published",
          v_err < 5e-4 and abs(s0.v_min_pu_estimate - fd.PUBLISHED_V_MIN_PU) < 0.01,
          f"min {s0.v_min_pu_estimate:.5f} pu @ {s0.v_estimate_at_peak.idxmin()} "
          f"(hand {v18_hand:.5f}, published AC {fd.PUBLISHED_V_MIN_PU} pu)")
    metric("s0_v_min_pu_est", f6(s0.v_min_pu_estimate))
    metric("s0_v_max_pu_est", f6(s0.v_max_pu_estimate))
    metric("s0_v18_hand_err_pu", f"{v_err:.2e}")

    q_br1 = fd.PUBLISHED_TOTAL_REACTIVE_MVAR * shape[20]
    p_br1 = float(p0[20])
    br1_loss = (p_br1 ** 2 + q_br1 ** 2) * 0.0922 / config.V_LL_KV ** 2
    check("C11", "S0 loss estimate positive and hand-checked",
          s0.losses_mwh_estimate > 0 and abs(br1_loss - 10.9824e-3) < 1e-8,
          f"{s0.losses_mwh_estimate:.3f} MWh/day, branch-1 peak "
          f"{br1_loss * 1000:.2f} kW (hand 10.982 kW)")
    metric("s0_losses_mwh_est", f6(s0.losses_mwh_estimate))
    metric("s0_loss_peak_mw_est", f6(s0.losses_peak_mw_estimate))
    metric("s0_branch1_loss_peak_mw", f6(br1_loss))

    mp0 = s0.lmp_per_mwh.to_numpy()
    check("C12", "S0 LMPs flat at the grid price",
          np.allclose(mp0, config.GRID_IMPORT_PRICE, atol=1e-6),
          f"all buses, all hours {config.GRID_IMPORT_PRICE} $/MWh")
    metric("s0_lmp_min_per_mwh", f6(mp0.min()))
    metric("s0_lmp_max_per_mwh", f6(mp0.max()))

    # ---- S1 / S2 ------------------------------------------------------------
    s1 = scenarios.run_scenario(config.SCENARIOS["S1"], profs)
    check("C13", "S1 high-DER stress materializes",
          s1.status.ok and s1.curtailment_rate > 0.05
          and 0.3 < s1.renewable_penetration_frac < 1.0,
          f"curtailment {s1.curtailment_rate * 100:.2f} %, penetration "
          f"{s1.renewable_penetration_frac * 100:.2f} %")
    metric("s1_total_cost_usd", f6(s1.status.objective_usd))
    metric("s1_curtailment_rate", f6(s1.curtailment_rate))
    metric("s1_pv_curtailment_rate", f6(s1.pv_curtailment_rate))
    metric("s1_wind_curtailment_rate", f6(s1.wind_curtailment_rate))
    metric("s1_renewable_penetration_frac", f6(s1.renewable_penetration_frac))
    metric("s1_max_line_loading_frac", f6(s1.line_loading_frac.to_numpy().max()))

    s2 = scenarios.run_scenario(config.SCENARIOS["S2"], profs)
    soc_ok = True
    if s2.status.ok and "bess_soc_mwh" in s2.dispatch:
        e = s2.dispatch["bess_soc_mwh"]["bess"]
        links = s2.dispatch["link_p0_mw"]
        for t in range(1, 24):
            delta = float(e.iloc[t] - e.iloc[t - 1])
            expect = (config.BESS_ETA_CH * float(links["bess_ch"].iloc[t])
                      - float(links["bess_dis"].iloc[t]))
            if abs(delta - expect) > 1e-6:
                soc_ok = False
                break
        soc_ok = soc_ok and float(e.min()) >= -1e-6 \
            and float(e.max()) <= config.BESS_ENERGY_MWH + 1e-6
    check("C14", "S2 BESS reduces curtailment, ledger consistent",
          s2.status.ok and s2.curtailment_rate < s1.curtailment_rate
          and s2.bess_throughput_mwh > 0.5 and soc_ok
          and s2.status.objective_usd < s1.status.objective_usd,
          f"curtailment {s2.curtailment_rate * 100:.2f} % (S1 "
          f"{s1.curtailment_rate * 100:.2f} %), throughput "
          f"{s2.bess_throughput_mwh:.2f} MWh")
    metric("s2_total_cost_usd", f6(s2.status.objective_usd))
    metric("s2_curtailment_rate", f6(s2.curtailment_rate))
    metric("s2_bess_throughput_mwh", f6(s2.bess_throughput_mwh))
    metric("s2_bess_degradation_cost_usd", f6(s2.bess_degradation_cost_usd))
    metric("s2_bess_cost_savings_usd",
           f6(s1.status.objective_usd - s2.status.objective_usd))
    metric("s2_renewable_penetration_frac", f6(s2.renewable_penetration_frac))
    metric("s2_max_line_loading_frac", f6(s2.line_loading_frac.to_numpy().max()))

    # ---- S3 -----------------------------------------------------------------
    s3, passes = scenarios.run_s3(profs)
    check("C15", "S3 100% renewable-penetration target reached",
          s3.status.ok and s3.renewable_penetration_frac >= 1.0,
          f"fleet scale k={s3.der_scale:.3f} "
          f"({'two-pass' if 'k2' in passes else 'single-pass'}), penetration "
          f"{s3.renewable_penetration_frac * 100:.2f} %, curtailment "
          f"{s3.curtailment_rate * 100:.2f} %")
    metric("s3_der_scale", f6(s3.der_scale))
    metric("s3_renewable_penetration_frac", f6(s3.renewable_penetration_frac))
    metric("s3_curtailment_rate", f6(s3.curtailment_rate))
    metric("s3_total_cost_usd", f6(s3.status.objective_usd))
    metric("s3_import_mwh", f6(s3.import_mwh))
    metric("s3_max_line_loading_frac", f6(s3.line_loading_frac.to_numpy().max()))

    # ---- LMP sanity ---------------------------------------------------------
    spreads = []
    for res in (s1, s2, s3):
        llf = res.line_loading_frac
        binding = (llf >= 0.999).any(axis=1)
        if binding.any():
            spread = (res.lmp_per_mwh.max(axis=1) - res.lmp_per_mwh.min(axis=1))
            spreads.append(float(spread[binding].max()))
    all_mp = np.concatenate([r.lmp_per_mwh.to_numpy().ravel()
                             for r in (s0, s1, s2, s3)])
    check("C16", "LMP sanity: bounded, decoupled under congestion",
          all_mp.min() >= -1e-6 and all_mp.max() <= config.VOLL + 1e-6
          and bool(spreads) and max(spreads) > 1e-3,
          f"prices in [{all_mp.min():.2f}, {all_mp.max():.2f}] $/MWh; max "
          f"congested-hour bus spread {max(spreads):.2f} $/MWh")
    metric("lmp_spread_max_usd_per_mwh", f6(max(spreads)))

    # ---- determinism --------------------------------------------------------
    r1, r2 = scenarios.replay_s1(profs)
    obj_delta = abs(r1.status.objective_usd - r2.status.objective_usd)
    disp_delta = float(np.abs(r1.dispatch["gen_p_mw"].to_numpy()
                              - r2.dispatch["gen_p_mw"].to_numpy()).max())
    check("C17", "deterministic replay", obj_delta == 0.0 and disp_delta == 0.0,
          f"objective delta {obj_delta:.1e} USD, dispatch delta "
          f"{disp_delta:.1e} MW")
    metric("replay_objective_delta_usd", f"{obj_delta:.1e}")
    metric("replay_dispatch_max_abs_delta_mw", f"{disp_delta:.1e}")

    # ---- PV sweep -----------------------------------------------------------
    sweep_plain = scenarios.pv_sweep(profs, with_bess=False)
    sweep_bess = scenarios.pv_sweep(profs, with_bess=True)
    rates_p = [r for _, r in sweep_plain]
    rates_b = [r for _, r in sweep_bess]
    mono_p = all(b >= a - 1e-12 for a, b in zip(rates_p, rates_p[1:]))
    mono_b = all(b >= a - 1e-12 for a, b in zip(rates_b, rates_b[1:]))
    check("C18", "curtailment monotone in installed PV",
          mono_p and mono_b and rates_p[-1] > rates_p[0],
          "multipliers " + ", ".join(f"{m:g}" for m, _ in sweep_plain)
          + " -> rates " + ", ".join(f"{r:.4f}" for r in rates_p))
    metric("sweep_pv_multipliers", "/".join(f"{m:g}" for m, _ in sweep_plain))
    metric("sweep_curtailment_rates_nobess",
           "/".join(f"{r:.4f}" for r in rates_p))
    metric("sweep_curtailment_rates_bess",
           "/".join(f"{r:.4f}" for r in rates_b))

    # ---- edge cases ---------------------------------------------------------
    from feeder33.build import build_feeder_network, validate_unique_names
    topo_raised = False
    try:
        build_feeder_network(config.SCENARIOS["S1"], profs,
                             exclude_branches=("br_17_17_18",))
    except TopologyError:
        topo_raised = True
    check("C19", "edge: disconnected bus rejected", topo_raised,
          "dropping branch 17-18 raises TopologyError before any solve")

    dup_raised = False
    try:
        validate_unique_names(["bus_01", "bus_02", "bus_01"], "bus")
    except DuplicateNameError:
        dup_raised = True
    check("C20", "edge: duplicate bus name rejected", dup_raised,
          "DuplicateNameError raised before components reach PyPSA")

    nan_rejected = False
    bad = {"load": np.asarray(shape).copy(), "solar": dict(profs["solar"]),
           "wind": dict(profs["wind"]), "snapshots": np.arange(24)}
    bad["solar"]["bus_11"] = np.asarray(bad["solar"]["bus_11"]).copy()
    bad["solar"]["bus_11"][12] = np.nan
    try:
        profiles.validate_profiles(bad)
    except ProfileError:
        nan_rejected = True
    check("C21", "edge: NaN profile rejected", nan_rejected,
          "NaN injected into the solar profile raises ProfileError")

    net0 = build_twobus(s_nom_mva=5.0, load_mw=0.0)
    st0 = opf.solve(net0, demand_ok=True)
    zero_ok = (st0.ok and abs(float(net0.lines_t.p0["line_AB"].iloc[0])) < 1e-9
               and abs(st0.objective_usd) < 1e-9)
    check("C22", "edge: zero-load night case", zero_ok,
          "zero load -> zero flow, zero cost, no crash")

    net_b0 = build_feeder_network(config.SCENARIOS["S2"], profs)
    net_b0.stores.loc["bess", "e_cyclic"] = False
    net_b0.stores.loc["bess", "e_initial"] = 0.0
    stb = opf.solve(net_b0, demand_ok=True)
    empty_ok = stb.ok and float(net_b0.stores_t.e["bess"].min()) >= -1e-6
    check("C23", "edge: BESS empty at horizon start", empty_ok,
          "non-cyclic store with e_initial 0 solves; SOC stays in [0, 3] MWh")

    net_i = build_twobus(s_nom_mva=0.6, load_mw=1.0,
                         pv_available_mw=1.5, pv_must_take=True)
    st_i = opf.solve(net_i, demand_ok=False)
    infeas_flagged = (not st_i.ok) and st_i.termination == "infeasible"
    check("C24", "edge: must-take over-generation flagged INFEASIBLE",
          infeas_flagged,
          "status surfaced as a flag, not a crash; scenarios avoid it by "
          "allowing curtailment (documented design)")

    cost_err = max(abs(r.cost_decomposition_err_usd)
                   for r in (s0, s1, s2, s3) if r.status.ok)
    check("C25", "cost decomposition audit", cost_err < 1e-4,
          f"objective == sum(marginal_cost x dispatch) within {cost_err:.1e} USD")
    metric("cost_decomposition_max_err_usd", f"{cost_err:.1e}")

    # ---- figures ------------------------------------------------------------
    fig_dispatch_stack(s2)
    fig_lmp_curve(s1, s3)
    fig_curtailment_vs_pv(sweep_plain, sweep_bess)
    fig_voltage_band(s0, s2, s3)
    written = sorted(p.name for p in IMG_DIR.glob("*.png"))
    sizes_ok = all((IMG_DIR / n).stat().st_size > 10_000 for n in written)
    check("C26", "figures written", len(written) == 4 and sizes_ok,
          f"{len(written)} PNG files in docs/img/")
    metric("figures_written", len(written))

    n_pass = sum(1 for _c, _n, ok in CHECKS if ok)
    print(f"\n{n_pass}/{len(CHECKS)} checks passed")
    print(f"figures written to {str(IMG_DIR)}/ ({len(written)} PNG files)")
    return 0 if n_pass == len(CHECKS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
