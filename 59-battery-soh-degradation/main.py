"""Battery SoH degradation tracker 59 - validation script.

Multi-year semi-empirical fade: calendar (Arrhenius T + voltage power
law) + cyclic (Ah-throughput x C-rate x DoD) aging, resistance growth
coupled to fade, SoH = Q/Q0, years-to-EOL at 80%.  Every component is
checked against its own analytic form.  One PASS/FAIL per check.

    python3 main.py

Simulated textbook-style semi-empirical model on a disclosed driving
profile - no real EV fleet data, no warranty claim.  Deterministic.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from soh import (Params, arrhenius_ratio, calendar_fade_analytic,
                 cyclic_fade_analytic, simulate, years_to_eol)  # noqa: E402
from soh.model import K_R  # noqa: E402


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
    p = Params()
    s = simulate(p)

    print("Battery SoH degradation 59 - main.py (semi-empirical model; "
          "disclosed profile, no real fleet data)")
    print("Configuration")
    print(f"  cell Q0 = {p.q0_ah:.0f} Ah @ {p.pack_v:.0f} V pack; profile: "
          f"{p.km_per_day:.0f} km/day x {p.kwh_per_km} kWh/km = "
          f"{p.ah_per_day():.2f} Ah/day, C = {p.c_rate}, DoD = {p.dod}")
    print(f"  storage {p.t_c:.0f} C, V_cell {p.v_cell} V; {p.years} years "
          f"x {p.days_per_year} days; EOL at SoH <= {p.eol_soh}")
    print("  deterministic: daily sums, no randomness")

    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    n_days = p.years * p.days_per_year

    # ============================================ 1 structure
    rep.section("Simulation structure")
    rep.check("G01", f"per-day arrays of length {n_days}",
              len(s["soh"]) == n_days and len(s["r_rel"]) == n_days
              and len(s["ah_cum"]) == n_days,
              f"len {len(s['soh'])}")
    rep.check("P01", "Ah-throughput accumulates linearly: ah_cum[-1] = "
              "Ah/day x days",
              abs(s["ah_cum"][-1] - s["ah_day"] * n_days) < 1e-9,
              f"ah_cum[-1] = {s['ah_cum'][-1]:.1f} Ah")
    rep.metric("ah_total_10yr", s["ah_cum"][-1])

    # ============================================ 2 calendar aging
    rep.section("Calendar aging (Arrhenius x voltage)")
    p_cal = Params(km_per_day=0.0)               # no driving -> cyclic 0
    s_cal = simulate(p_cal)
    f_cal_an = calendar_fade_analytic(p_cal)
    rep.check("C01", "calendar-only fade matches analytic sum "
              "A exp(-Ea/RT) V^g x days",
              abs((1 - s_cal["soh"][-1]) - f_cal_an) < 1e-12,
              f"sim {1 - s_cal['soh'][-1]:.6f} vs analytic {f_cal_an:.6f}")
    p_hot = Params(t_c=45.0, km_per_day=0.0)
    ratio_sim = (1 - simulate(p_hot)["soh"][-1]) / (1 - s_cal["soh"][-1])
    ratio_th = arrhenius_ratio(p_cal.t_c, p_hot.t_c)
    rep.check("C02", "fade(45 C)/fade(25 C) matches Arrhenius ratio "
              "exp(-Ea/R (1/T2 - 1/T1))",
              abs(ratio_sim / ratio_th - 1) < 1e-3,
              f"sim {ratio_sim:.2f} vs theory {ratio_th:.2f}")
    rep.metric("arrhenius_ratio_45_25", ratio_th)

    # ============================================ 3 cyclic aging
    rep.section("Cyclic aging (Ah x C-rate x DoD)")
    p_cyc = Params(v_cell=0.0)                    # V=0 -> calendar 0
    s_cyc = simulate(p_cyc)
    f_cyc_an = cyclic_fade_analytic(p_cyc, s_cyc["ah_cum"][-1])
    rep.check("Y01", "cyclic-only fade matches A_cyc C^a DoD^b Ah/Q0",
              abs((1 - s_cyc["soh"][-1]) - f_cyc_an) < 1e-12,
              f"sim {1 - s_cyc['soh'][-1]:.6f} vs analytic {f_cyc_an:.6f}")
    f_tot = calendar_fade_analytic(p) + cyclic_fade_analytic(p, s["ah_cum"][-1])
    rep.check("Y02", "total fade = calendar + cyclic (superposition)",
              abs((1 - s["soh"][-1]) - f_tot) < 1e-12,
              f"sim {1 - s['soh'][-1]:.6f} vs {f_tot:.6f}")

    # ============================================ 4 SoH / EOL
    rep.section("SoH trajectory and end of life")
    rep.check("S01", "SoH monotone non-increasing",
              np.all(np.diff(s["soh"]) <= 1e-15),
              f"SoH[0] {s['soh'][0]:.4f} -> SoH[-1] {s['soh'][-1]:.4f}")
    rep.metric("soh_end", s["soh"][-1])
    eol = years_to_eol(p)
    rep.check("S02", "EOL (SoH <= 0.80) reached within the 10-year "
              "window (6-10 yr)",
              6.0 <= eol <= 10.0,
              f"years to EOL = {eol:.2f}")
    rep.metric("years_to_eol", eol)
    eol_hot = years_to_eol(Params(t_c=35.0))
    rep.check("S03", "hotter fleet (35 C) reaches EOL earlier",
              eol_hot < eol,
              f"35 C: {eol_hot:.2f} yr < 25 C: {eol:.2f} yr")

    # ============================================ 5 resistance growth
    rep.section("Internal resistance growth")
    rep.check("R01", "R/R0 monotone increasing and within (1.2, 2.0) at "
              "year 10",
              np.all(np.diff(s["r_rel"]) >= -1e-15)
              and 1.2 < s["r_rel"][-1] < 2.0,
              f"R/R0[-1] = {s['r_rel'][-1]:.4f}")
    rep.metric("r_rel_end", s["r_rel"][-1])
    rep.check("R02", "R growth coupled to fade: R/R0 - 1 = K_R (1 - SoH)",
              abs((s["r_rel"][-1] - 1) - K_R * (1 - s["soh"][-1])) < 1e-12,
              f"{s['r_rel'][-1]-1:.6f} vs {K_R*(1-s['soh'][-1]):.6f}")

    if make_plots:
        _make_figure(img_dir, p, s)

    ok = all(pp for _cid, pp in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, p, s):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))
    ax1.plot(s["years"], s["soh"] * 100, lw=1.5, label="25 C fleet")
    s_hot = simulate(Params(t_c=35.0))
    ax1.plot(s_hot["years"], s_hot["soh"] * 100, lw=1.5, ls="--",
             label="35 C fleet")
    ax1.axhline(p.eol_soh * 100, color="r", ls=":", lw=1, label="EOL 80%")
    ax1.set_xlabel("years")
    ax1.set_ylabel("SoH (%)")
    ax1.set_title("Capacity fade (semi-empirical, simulated)")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(s["years"], s["r_rel"], lw=1.5, label="25 C")
    ax2.plot(s_hot["years"], s_hot["r_rel"], lw=1.5, ls="--",
             label="35 C")
    ax2.set_xlabel("years")
    ax2.set_ylabel("R / R0")
    ax2.set_title("Internal resistance growth")
    ax2.legend()
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "soh_degradation.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, pp in _results if pp)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
