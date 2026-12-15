"""Data-center short-circuit matrix analysis 63 - validation script.

480 V radial network (utility -> 2 MVA transformer -> main bus ->
100 m cable -> PDU bus).  Builds sequence Zbus matrices by Ybus
inversion, computes 3-phase and line-to-ground fault currents and the
asymmetrical peak, and checks installed breaker AIC ratings.  Every
number is cross-checked against an independent series-impedance hand
calc.  One PASS/FAIL per check, METRIC lines, figure into docs/img/.

    python3 main.py

Disclosed textbook method (IEC 60909 / IEEE 1584 style) on simulated
data - no compliance claim, no real installation analyzed.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from scfault import (C_MAX, NETWORK, UN, build_sequence_zbus, bus_names,
                    cable_impedance, evaluate_breakers, peak_asym,
                    rx_ratio, slg, source_impedance, three_phase,
                    xfmr_impedance)  # noqa: E402

BREAKERS = {"main_bus": 65e3, "pdu_bus": 18e3}     # AIC ratings [A]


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


def hand_calc():
    """Independent series-impedance calc (no matrix inversion)."""
    zs = source_impedance(1) + xfmr_impedance(1)
    zc = cable_impedance(1)
    i_main = C_MAX * UN / (math.sqrt(3) * abs(zs))
    i_pdu = C_MAX * UN / (math.sqrt(3) * abs(zs + zc))
    z0s = source_impedance(0) + xfmr_impedance(0)
    z0c = cable_impedance(0)
    i_slg_main = math.sqrt(3) * C_MAX * UN / abs(2 * zs + z0s)
    i_slg_pdu = math.sqrt(3) * C_MAX * UN / abs(2 * (zs + zc)
                                                 + (z0s + z0c))
    return {"main_3ph": i_main, "pdu_3ph": i_pdu,
            "main_slg": i_slg_main, "pdu_slg": i_slg_pdu,
            "z_main": zs, "z_pdu": zs + zc}


def run_checks(make_plots=True):
    rep = Report()
    nets = build_sequence_zbus()
    names, z1 = nets[1]
    _n2, z2 = nets[2]
    _n0, z0 = nets[0]
    hand = hand_calc()
    faults = {n: three_phase(z1, k) for k, n in enumerate(names)}
    slgs = {n: slg(z1, z2, z0, k) for k, n in enumerate(names)}
    rxs = {n: rx_ratio(z1, k) for k, n in enumerate(names)}
    peaks = {n: peak_asym(faults[n], rxs[n]) for n in names}

    print("Short-circuit matrix analysis 63 - main.py (480 V radial "
          "network, simulated data; IEC 60909/IEEE 1584-style textbook "
          "method, no compliance claim)")
    print("Configuration")
    print(f"  Un = {UN:.0f} V, c = {C_MAX}; source "
          f"{NETWORK['source']['mva_sc']/1e6:.0f} MVA X/R "
          f"{NETWORK['source']['x_over_r']:.0f}; transformer "
          f"{NETWORK['xfmr']['s_mva']:.0f} MVA uk "
          f"{NETWORK['xfmr']['uk']*100:.0f}% X/R "
          f"{NETWORK['xfmr']['x_over_r']:.0f}; cable 100 m "
          f"R1 {NETWORK['cable']['r1']*1e3:.2f} mOhm X1 "
          f"{NETWORK['cable']['x1']*1e3:.1f} mOhm")
    print(f"  buses: {names}; breakers AIC: "
          + ", ".join(f"{b} {a/1e3:.0f} kA" for b, a in BREAKERS.items()))
    print("  deterministic: matrix algebra, no randomness")

    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 Zbus structure
    rep.section("Sequence Zbus structure")
    rep.check("G01", "Zbus symmetric with positive driving-point R, X",
              np.allclose(z1, z1.T) and np.allclose(z2, z2.T)
              and np.all(np.real(np.diag(z1)) > 0)
              and np.all(np.imag(np.diag(z1)) > 0),
              f"Z1 diag = {np.round(np.diag(z1)*1e3, 3)} mOhm")
    rep.check("G02", "driving-point impedance grows downstream "
              "(cable adds impedance)",
              abs(z1[1, 1]) > abs(z1[0, 0]),
              f"|Z main| {abs(z1[0,0])*1e3:.3f} mOhm < |Z pdu| "
              f"{abs(z1[1,1])*1e3:.3f} mOhm")

    # ============================================ 2 fault currents
    rep.section("Symmetrical (3-phase and line-to-ground) fault currents")
    rep.check("S01", "3ph fault at main bus matches series hand calc "
              "(< 0.5%)",
              abs(faults["main_bus"] - hand["main_3ph"]) / hand["main_3ph"]
              < 5e-3,
              f"Zbus {faults['main_bus']/1e3:.3f} kA vs hand "
              f"{hand['main_3ph']/1e3:.3f} kA")
    rep.check("S02", "3ph fault at PDU bus matches hand calc (< 0.5%)",
              abs(faults["pdu_bus"] - hand["pdu_3ph"]) / hand["pdu_3ph"]
              < 5e-3,
              f"Zbus {faults['pdu_bus']/1e3:.3f} kA vs hand "
              f"{hand['pdu_3ph']/1e3:.3f} kA")
    rep.metric("ik_main_kA", faults["main_bus"] / 1e3)
    rep.metric("ik_pdu_kA", faults["pdu_bus"] / 1e3)
    rep.check("S03", "3ph fault decreases downstream",
              faults["pdu_bus"] < faults["main_bus"],
              f"{faults['main_bus']/1e3:.2f} kA -> "
              f"{faults['pdu_bus']/1e3:.2f} kA")
    rep.check("A01", "SLG fault at main bus matches sequence hand calc "
              "(< 0.5%)",
              abs(slgs["main_bus"] - hand["main_slg"]) / hand["main_slg"]
              < 5e-3,
              f"Zbus {slgs['main_bus']/1e3:.3f} kA vs hand "
              f"{hand['main_slg']/1e3:.3f} kA")
    rep.check("A02", "SLG < 3ph at both buses (Z0 path adds impedance)",
              slgs["main_bus"] < faults["main_bus"]
              and slgs["pdu_bus"] < faults["pdu_bus"],
              f"main {slgs['main_bus']/1e3:.2f} < "
              f"{faults['main_bus']/1e3:.2f} kA; pdu "
              f"{slgs['pdu_bus']/1e3:.2f} < {faults['pdu_bus']/1e3:.2f} kA")
    rep.metric("slg_main_kA", slgs["main_bus"] / 1e3)

    # ============================================ 3 asymmetrical peak
    rep.section("Asymmetrical peak (DC offset) ip = kappa sqrt(2) I\"k")
    rep.check("P01", "kappa = 1.02 + 0.98 exp(-3 R/X) in (1, 2), main "
              "bus > 1.4 (high X/R), and ip matches kappa sqrt(2) I\"k",
              all(1.0 < peaks[n][1] < 2.0 for n in names)
              and peaks["main_bus"][1] > 1.4
              and all(abs(peaks[n][0]
                          - peaks[n][1] * math.sqrt(2) * faults[n])
                      < 1e-9 for n in names),
              f"main: kappa {peaks['main_bus'][1]:.3f}, ip "
              f"{peaks['main_bus'][0]/1e3:.2f} kA; pdu: kappa "
              f"{peaks['pdu_bus'][1]:.3f}, ip {peaks['pdu_bus'][0]/1e3:.2f} kA")
    rep.metric("ip_main_kA", peaks["main_bus"][0] / 1e3)
    rep.check("P02", "R/X at main bus matches hand-calc R/X (< 1%)",
              abs(rxs["main_bus"] - (hand["z_main"].real
                                     / hand["z_main"].imag))
              / (hand["z_main"].real / hand["z_main"].imag) < 0.01,
              f"Zbus R/X {rxs['main_bus']:.3f} vs hand "
              f"{hand['z_main'].real/hand['z_main'].imag:.3f}")

    # ============================================ 4 breaker AIC
    rep.section("Breaker AIC (breaking capacity) verification")
    viol = evaluate_breakers(faults, BREAKERS)
    rep.check("B01", "installed breakers (65 kA main, 18 kA PDU) safely "
              "above 3ph fault levels: no violations",
              viol == [],
              f"violations = {viol or 'none'}; margins main "
              f"{BREAKERS['main_bus']/faults['main_bus']:.1f}x, pdu "
              f"{BREAKERS['pdu_bus']/faults['pdu_bus']:.1f}x")
    undersized = {"main_bus": 65e3, "pdu_bus": 10e3}
    viol2 = evaluate_breakers(faults, undersized)
    rep.check("B02", "undersized PDU breaker (10 kA) correctly flagged",
              any("pdu_bus" in v and "exceeds" in v for v in viol2),
              f"violations = {viol2}")
    mid = {"main_bus": 50e3, "pdu_bus": 18e3}   # between I"k and ip at main
    viol3 = evaluate_breakers(faults, mid)
    rep.check("B03", "AIC comparison uses I\"k (symmetrical), not ip: a "
              "50 kA main breaker passes although ip > 50 kA",
              viol3 == [] and peaks["main_bus"][0] > mid["main_bus"]
              and faults["main_bus"] < mid["main_bus"],
              f"I\"k main {faults['main_bus']/1e3:.1f} kA < 50 kA < ip "
              f"{peaks['main_bus'][0]/1e3:.1f} kA -> no violation")

    if make_plots:
        _make_figure(img_dir, names, faults, slgs, peaks, BREAKERS)

    ok = all(p for _cid, p in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, names, faults, slgs, peaks, breakers):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    x = np.arange(len(names))
    w = 0.27
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(x - w, [faults[n] / 1e3 for n in names], w, label='3ph I"k')
    ax.bar(x, [slgs[n] / 1e3 for n in names], w, label="SLG")
    ax.bar(x + w, [peaks[n][0] / 1e3 for n in names], w,
           label="asym peak ip")
    for i, n in enumerate(names):
        ax.axhline(breakers[n] / 1e3, xmin=i / len(names),
                   xmax=(i + 1) / len(names), color="tab:red", lw=2)
    ax.text(len(names) - 0.4, breakers[names[-1]] / 1e3 + 0.5,
            "AIC ratings (red)", color="tab:red")
    ax.set_xticks(x)
    ax.set_xticklabels(names)
    ax.set_ylabel("fault current (kA)")
    ax.set_title("480 V data-center fault levels vs breaker AIC "
                 "(simulated, textbook method)")
    ax.legend()
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(img_dir / "fault_levels.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
