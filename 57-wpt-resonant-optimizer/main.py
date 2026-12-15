"""EV wireless resonant charger optimizer 57 - validation script.

85 kHz coupled-inductor WPT pads (M = k sqrt(L1 L2)), frequency-domain
phasor solves for SS and LCC compensation, efficiency vs misalignment,
power transfer vs misalignment (LCC flatness), and tuning-cap sweeps
(optimal C at the analytic 1/(w^2 L) values).  One PASS/FAIL per check.

    python3 main.py

Disclosed textbook circuit model - no EV, no charger hardware, no
SAE J2954 compliance claim.  Deterministic phasor algebra.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from wpt import (F0, L1, L2, LF, VS1, W0, c_lcc2, c_lcc_f, c_lcc_p, c_ss1,
                 c_ss2, eff_ss_analytic, mutual, solve_lcc, solve_ss,
                 sweep_cap, sweep_k)  # noqa: E402

RL = 12.0          # reflected battery load [ohm]
K_NOM = 0.3
KS = (0.1, 0.2, 0.3, 0.4, 0.5)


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
    r_ss = solve_ss(K_NOM, c_ss1(), c_ss2(), RL)
    r_lcc = solve_lcc(K_NOM, c_lcc_f(), c_lcc_p(), c_lcc2(), RL)

    print("WPT resonant charger 57 - main.py (85 kHz coupled pads, SS + "
          "LCC; textbook phasor model, no hardware)")
    print("Configuration")
    print(f"  f0 = {F0/1e3:.0f} kHz, L1 = L2 = {L1*1e6:.0f} uH, "
          f"LF = 50 uH, R1 = 2.0, R2 = 0.5 ohm, Vs1 = 4/pi x 400 V = "
          f"{VS1:.1f} V, RL = {RL:.0f} ohm, k_nom = {K_NOM}")
    print("  tuning: C1=C2=1/(w^2 L), Cf=1/(w^2 Lf), Cp=1/(w^2 (Lf+L1))")
    print("  deterministic: phasor algebra, no randomness")

    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 coupling + efficiency
    rep.section("Mutual inductance and efficiency vs theory")
    rep.check("G01", "M = k sqrt(L1 L2) exactly",
              abs(mutual(K_NOM) - K_NOM * np.sqrt(L1 * L2)) < 1e-15,
              f"M = {mutual(K_NOM)*1e6:.2f} uH at k = {K_NOM}")
    th = eff_ss_analytic(K_NOM, RL)
    rep.check("E01", "SS efficiency at k=0.3 matches reflected-impedance "
              "theory (< 0.5%)",
              abs(r_ss["eff"] - th) / th < 5e-3,
              f"sim {r_ss['eff']*100:.2f}% vs theory {th*100:.2f}%")
    rep.check("E01b", "LCC efficiency matches the same theory (< 0.5%)",
              abs(r_lcc["eff"] - th) / th < 5e-3,
              f"LCC {r_lcc['eff']*100:.2f}%")
    rep.metric("eff_nom_pct", r_ss["eff"] * 100)
    rep.check("P01", "SS output power at k=0.3 in [2.5, 3.2] kW",
              2.5e3 < r_ss["p_out"] < 3.2e3,
              f"P_out = {r_ss['p_out']/1e3:.3f} kW")
    rep.metric("p_out_nom_kW", r_ss["p_out"] / 1e3)

    # ============================================ 2 misalignment sweep
    rep.section("Coil misalignment sweep (k = 0.1 .. 0.5)")
    s_ss = sweep_k("ss", RL, KS)
    s_lcc = sweep_k("lcc", RL, KS)
    effs_ss = s_ss["eff"]
    effs_lcc = s_lcc["eff"]
    rep.check("E02", "efficiency increases monotonically with k (both "
              "topologies)",
              all(np.diff(effs_ss) > 0) and all(np.diff(effs_lcc) > 0),
              "SS " + " ".join(f"{e*100:.1f}" for e in effs_ss) + "%")
    rep.metric("eff_k01_pct", effs_ss[0] * 100)
    rep.metric("eff_k05_pct", effs_ss[-1] * 100)
    p_ss = np.array(s_ss["p_out"])
    p_lcc = np.array(s_lcc["p_out"])
    flat_ss = p_ss.max() / p_ss.min()
    flat_lcc = p_lcc.max() / p_lcc.min()
    rep.check("T03", "LCC output power flatter vs misalignment than SS "
              "(max/min ratio smaller)",
              flat_lcc < flat_ss,
              f"LCC {flat_lcc:.2f}x vs SS {flat_ss:.2f}x")

    # ============================================ 3 tuning cap sweeps
    rep.section("Optimal tuning capacitance sweeps (factor 0.8..1.2)")
    s_c1 = sweep_cap("ss", "c1", RL, K_NOM)
    arg_c1 = s_c1["factor"][int(np.argmax(s_c1["p_out"]))]
    rep.check("T01", "SS primary cap: max power at factor 1.0 "
              "(C1 = 1/(w^2 L1))",
              arg_c1 == 1.0,
              f"argmax p_out at factor {arg_c1}; p_out "
              + " ".join(f"{p/1e3:.2f}" for p in s_c1["p_out"]) + " kW")
    s_c2 = sweep_cap("ss", "c2", RL, K_NOM)
    arg_c2 = s_c2["factor"][int(np.argmax(s_c2["eff"]))]
    rep.check("T02", "SS secondary cap: max efficiency at factor 1.0 "
              "(C2 = 1/(w^2 L2))",
              arg_c2 == 1.0,
              f"argmax eff at factor {arg_c2}")
    s_c2l = sweep_cap("lcc", "c2", RL, K_NOM)
    arg_c2l = s_c2l["factor"][int(np.argmax(s_c2l["eff"]))]
    rep.check("T04", "LCC secondary cap: max efficiency at factor 1.0",
              arg_c2l == 1.0,
              f"argmax eff at factor {arg_c2l}")
    rep.check("T05", "all tuning caps equal the analytic 1/(w^2 L) forms",
              abs(c_ss1() - 1 / (W0 ** 2 * L1)) < 1e-18
              and abs(c_ss2() - 1 / (W0 ** 2 * L2)) < 1e-18
              and abs(c_lcc_f() - 1 / (W0 ** 2 * LF)) < 1e-18
              and abs(c_lcc_p() - 1 / (W0 ** 2 * (LF + L1))) < 1e-18
              and abs(c_lcc2() - 1 / (W0 ** 2 * L2)) < 1e-18,
              f"C1 {c_ss1()*1e9:.3f} nF, C2 {c_ss2()*1e9:.3f} nF, "
              f"Cf {c_lcc_f()*1e9:.3f} nF, Cp {c_lcc_p()*1e9:.3f} nF")

    if make_plots:
        _make_figure(img_dir, s_ss, s_lcc, s_c1, s_c2)

    ok = all(p for _cid, p in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, s_ss, s_lcc, s_c1, s_c2):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))
    ax1.plot(s_ss["k"], [e * 100 for e in s_ss["eff"]], "o-",
             label="SS efficiency")
    ax1.plot(s_lcc["k"], [e * 100 for e in s_lcc["eff"]], "s--",
             label="LCC efficiency")
    ax1.set_xlabel("coupling k (misalignment)")
    ax1.set_ylabel("efficiency (%)")
    ax1.set_title("85 kHz WPT efficiency vs misalignment (simulated)")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(s_ss["k"], [p / 1e3 for p in s_ss["p_out"]], "o-",
             label="SS P_out")
    ax2.plot(s_lcc["k"], [p / 1e3 for p in s_lcc["p_out"]], "s--",
             label="LCC P_out (flatter)")
    ax2.set_xlabel("coupling k")
    ax2.set_ylabel("output power (kW)")
    ax2.set_title("Power transfer vs misalignment")
    ax2.legend()
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "wpt_misalignment.png", dpi=130)
    plt.close(fig)

    fig2, ax = plt.subplots(figsize=(6, 4))
    ax.plot(s_c1["factor"], [p / 1e3 for p in s_c1["p_out"]], "o-",
            label="P_out vs C1 factor")
    ax2b = ax.twinx()
    ax2b.plot(s_c2["factor"], [e * 100 for e in s_c2["eff"]], "s--",
              color="tab:red", label="eff vs C2 factor")
    ax.set_xlabel("capacitance factor (x nominal)")
    ax.set_ylabel("P_out (kW)")
    ax2b.set_ylabel("efficiency (%)", color="tab:red")
    ax.set_title("Tuning sweeps peak at the analytic 1/(w^2 L) values")
    ax.grid(alpha=0.3)
    fig2.tight_layout()
    fig2.savefig(img_dir / "wpt_tuning.png", dpi=130)
    plt.close(fig2)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
