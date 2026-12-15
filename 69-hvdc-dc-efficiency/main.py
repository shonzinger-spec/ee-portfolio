"""48 V vs 380 V DC data-center distribution efficiency - validation.

Parametric energy-balance checks: conductor physics (R = 2 rho L / A,
P = I^2 R), the (48/380)^2 current advantage of 380 V, conversion-chain
efficiency ordering, energy conservation, annualization, and the
annual waste matrix over load x length x copper cross-section.
One PASS/FAIL per check, METRIC lines, figure into docs/img/.

    python3 main.py

Simulated model with disclosed textbook-style efficiencies - no data
center was measured.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hvdc import (ARCHITECTURES, HOURS_YEAR, RHO_CU, bus_current,
                  conductor_resistance, conversion_loss, efficiency_chain,
                  line_loss, total_annual_waste, waste_matrix)  # noqa: E402

P_IT = 1.0e6            # 1 MW IT load (reference hall)
LEN = 50.0              # plant-to-rack distance [m]
AREA = 95.0             # copper cross-section [mm^2]
AREAS = [10, 25, 50, 95, 150, 240, 400]
LOADS = [1e5, 5e5, 1e6, 5e6, 1e7]        # 100 kW .. 10 MW
LENGTHS = [10.0, 50.0, 100.0]


class Report:
    def __init__(self):
        self.results = []
        self.metrics = {}
        self.sections = 0

    def section(self, title):
        self.sections += 1
        print(f"\n[{self.sections}] {title}")

    def check(self, check_id, description, passed, detail):
        self.results.append((check_id, bool(passed)))
        print(f"  {check_id} {description:<52s} {detail:<46s} "
              f"{'PASS' if passed else 'FAIL'}")

    def metric(self, name, value):
        self.metrics[name] = float(value)
        print(f"    METRIC {name} = {value:.6g}")


def run_checks(make_plots=True):
    rep = Report()
    print("48 V vs 380 V DC distribution 69 - main.py (simulated; "
          "textbook-style efficiencies, no data center measured)")
    print("Configuration")
    print(f"  reference hall: P_it = {P_IT/1e6:.0f} MW, L = {LEN:.0f} m, "
          f"A = {AREA:.0f} mm^2 copper, {HOURS_YEAR:.0f} h/yr")
    for a, cfg in ARCHITECTURES.items():
        names = " -> ".join(f"{n} {e*100:.1f}%" for n, e in cfg["stages"])
        print(f"  {a:<14s} bus {cfg['bus_v']:.0f} V, chain {names}, "
              f"eta = {efficiency_chain(a)*100:.2f}%")
    print("  deterministic: analytic model, no randomness")

    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 conductor physics
    rep.section("Copper conductor and line-loss physics")
    r = conductor_resistance(LEN, AREA)
    rep.check("P01", "R = 2 rho L / A with copper rho = 1.72e-8 ohm m",
              abs(r - 2 * 1.72e-8 * LEN / (AREA * 1e-6)) / r < 1e-12,
              f"R = {r:.6e} ohm (2 x {RHO_CU:g} x {LEN:.0f} / {AREA} mm^2)")
    r_small = conductor_resistance(LEN, AREA / 4)
    rep.check("P02", "loss scales as 1/A: quarter area -> 4x loss",
              abs(line_loss(P_IT, "48vdc", LEN, AREA / 4)
                  / line_loss(P_IT, "48vdc", LEN, AREA) - 4.0) < 1e-9,
              f"ratio = {line_loss(P_IT, '48vdc', LEN, AREA/4) / line_loss(P_IT, '48vdc', LEN, AREA):.4f}")
    l48 = line_loss(P_IT, "48vdc", LEN, AREA)
    l380 = line_loss(P_IT, "380vdc", LEN, AREA)
    ratio = l380 / l48
    rep.check("P03", "at equal power, 380 V line loss = (48/380)^2 of "
              "48 V",
              abs(ratio - (48.0 / 380.0) ** 2) < 1e-12,
              f"P_line 48V {l48/1e3:.2f} kW vs 380V {l380/1e3:.2f} kW "
              f"(ratio {ratio:.5f}, expect {(48/380)**2:.5f})")
    rep.metric("line_loss_48v_kW", l48 / 1e3)
    rep.metric("line_loss_380v_kW", l380 / 1e3)
    i48 = bus_current(P_IT, "48vdc")
    rep.check("P04", "bus currents: I_48 = P/48, I_380 = P/380",
              abs(i48 - P_IT / 48.0) < 1e-6
              and abs(bus_current(P_IT, "380vdc") - P_IT / 380.0) < 1e-6,
              f"I_48 = {i48:.0f} A, I_380 = {bus_current(P_IT, '380vdc'):.1f} A")

    # ============================================ 2 conversion chain
    rep.section("Conversion-stage efficiency chain")
    etas = {a: efficiency_chain(a) for a in ARCHITECTURES}
    rep.check("C01", "chain efficiency ordering 380vdc > 48vdc > "
              "ac_multistage",
              etas["380vdc"] > etas["48vdc"] > etas["ac_multistage"],
              " ".join(f"{a} {e*100:.2f}%" for a, e in etas.items()))
    rep.metric("eta_380vdc_pct", etas["380vdc"] * 100)
    rep.metric("eta_48vdc_pct", etas["48vdc"] * 100)
    rep.metric("eta_ac_pct", etas["ac_multistage"] * 100)
    c48 = conversion_loss(P_IT, "48vdc")
    rep.check("C02", "conversion loss = P(1/eta - 1) exactly",
              abs(c48 - P_IT * (1 / etas["48vdc"] - 1)) < 1e-6,
              f"48vdc conv loss {c48/1e3:.2f} kW at 1 MW")

    # ============================================ 3 energy balance
    rep.section("Energy balance and annualization (reference hall)")
    w48 = total_annual_waste(P_IT, "48vdc", LEN, AREA)
    w380 = total_annual_waste(P_IT, "380vdc", LEN, AREA)
    wac = total_annual_waste(P_IT, "ac_multistage", LEN, AREA)
    rep.check("E01", "energy conservation: P_in = P_it + P_line + P_conv",
              abs(w48["input_w"] - (P_IT + w48["line_w"] + w48["conv_w"]))
              < 1e-6,
              f"P_in {w48['input_w']/1e6:.6f} MW = 1 + "
              f"{w48['line_w']/1e3:.1f} kW + {w48['conv_w']/1e3:.1f} kW")
    rep.check("E02", "annual = hourly x 8760 h exactly",
              abs(w48["total_kwh"]
                  - (w48["line_w"] + w48["conv_w"]) * 8760.0 / 1e3)
              < 1e-6,
              f"total {w48['total_kwh']:.1f} kWh/yr")
    rep.metric("waste_48v_kwh_yr", w48["total_kwh"])
    rep.metric("waste_380v_kwh_yr", w380["total_kwh"])
    rep.metric("waste_ac_kwh_yr", wac["total_kwh"])
    rep.check("S01", "380 V HVDC wastes less than 48 V at the reference "
              "hall (< 80% of 48 V total)",
              w380["total_kwh"] < 0.8 * w48["total_kwh"],
              f"380V {w380['total_kwh']/1e3:.1f} MWh vs 48V "
              f"{w48['total_kwh']/1e3:.1f} MWh "
              f"({w380['total_kwh']/w48['total_kwh']*100:.1f}%)")
    rep.check("S02", "380 V also beats the multi-stage AC chain",
              w380["total_kwh"] < wac["total_kwh"],
              f"380V {w380['total_kwh']/1e3:.1f} vs AC "
              f"{wac['total_kwh']/1e3:.1f} MWh/yr")

    # ============================================ 4 waste matrix
    rep.section("Annual waste matrix: load x length x cross-section")
    P, L, A, m48 = waste_matrix(LOADS, LENGTHS, AREAS, "48vdc")
    _P, _L, _A, m380 = waste_matrix(LOADS, LENGTHS, AREAS, "380vdc")
    rep.check("G01", f"matrix shape ({len(LOADS)}, {len(LENGTHS)}, "
              f"{len(AREAS)}) and all finite/positive",
              m48.shape == (len(LOADS), len(LENGTHS), len(AREAS))
              and np.all(np.isfinite(m48)) and np.all(m48 > 0),
              f"shape {m48.shape}, range {m48.min():.3g} .. "
              f"{m48.max():.4g} kWh/yr")
    rep.check("S03", "waste decreases monotonically with copper area "
              "(every load/length)",
              all(np.all(np.diff(m48[:, j, :], axis=1) < 0)
                  for j in range(len(LENGTHS))),
              "max increase "
              f"{max(np.max(np.diff(m48[:, j, :], axis=1)) for j in range(len(LENGTHS))):.3g}")
    rep.check("S04", "waste increases monotonically with load",
              np.all(np.diff(m48[:, 0, :], axis=0) > 0),
              f"monotone over {len(LOADS)} loads")
    rep.check("S05", "380 V matrix below 48 V matrix at every cell "
              "(same load/length/area)",
              np.all(m380 < m48),
              f"max ratio {np.max(m380 / m48) * 100:.1f}% of 48 V")
    big = total_annual_waste(P_IT, "380vdc", LEN, 400.0)
    rep.check("S06", "with 400 mm^2 copper, 380 V line loss < 5% of IT "
              "load",
              big["line_w"] < 0.05 * P_IT,
              f"line loss {big['line_w']:.1f} W = "
              f"{big['line_w']/P_IT*100:.4f}% of {P_IT/1e6:.0f} MW")

    if make_plots:
        _make_figure(img_dir, P, L, A, m48, m380)

    ok = all(p for _cid, p in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, P, L, A, m48, m380):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    for ax, m, title in ((axes[0], m48, "48 V LV DC bus"),
                         (axes[1], m380, "380 V HVDC bus")):
        mid = m[:, len(L) // 2, :]        # L = 50 m slice
        im = ax.imshow(np.log10(mid), aspect="auto",
                       extent=[np.log10(A[0]), np.log10(A[-1]),
                               np.log10(P[-1]), np.log10(P[0])],
                       cmap="viridis")
        ax.set_xlabel("log10 copper area (mm^2)")
        ax.set_ylabel("log10 IT load (W)")
        ax.set_title(f"{title}: log10 annual waste (kWh/yr), L=50 m")
        fig.colorbar(im, ax=ax, label="log10 kWh/yr")
    fig.suptitle("Annual distribution + conversion waste matrix "
                 "(simulated)")
    fig.tight_layout()
    fig.savefig(img_dir / "waste_matrix.png", dpi=130)
    plt.close(fig)

    fig2, ax2 = plt.subplots(figsize=(8, 4.5))
    ref = [total_annual_waste(p, a, LEN, AREA)["total_kwh"]
           for a in ("ac_multistage", "48vdc", "380vdc") for p in [P_IT]]
    labels = ["AC multi-stage", "48 V DC", "380 V HVDC"]
    vals = [total_annual_waste(P_IT, a, LEN, AREA)["total_kwh"] / 1e3
            for a in ("ac_multistage", "48vdc", "380vdc")]
    bars = ax2.bar(labels, vals, color=["tab:gray", "tab:orange",
                                        "tab:green"])
    for b, v in zip(bars, vals):
        ax2.text(b.get_x() + b.get_width() / 2, v, f"{v:.1f} MWh/yr",
                 ha="center", va="bottom")
    ax2.set_ylabel("annual waste (MWh/yr)")
    ax2.set_title(f"Reference hall {P_IT/1e6:.0f} MW, L={LEN:.0f} m, "
                  f"A={AREA:.0f} mm^2 (simulated)")
    fig2.tight_layout()
    fig2.savefig(img_dir / "arch_compare.png", dpi=130)
    plt.close(fig2)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
