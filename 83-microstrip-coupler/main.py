"""Microstrip directional coupler S-parameter solver - validation script.

Even/odd-mode model of a 10 dB quarter-wave parallel-line coupler on
dispersive microstrip, swept 1..10 GHz: S11/S21/S31/S41, power
conservation, coupling peak, directivity and insertion loss.
One PASS/FAIL line per check, METRIC lines for the README, figures into
docs/img/.

    python3 main.py

Everything is simulation with textbook formulas (Hammerstad
quasi-static + simplified dispersion) on an FR4-like substrate: no
board was fabricated or measured, no compliance claim.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from coupler import Coupler, eps_eff, eps_eff_f, s_params, z0_microstrip  # noqa: E402

F_DESIGN = 5e9
C = Coupler(z0=50.0, coupling=0.3162)   # 10 dB coupler, quarter wave @ 5 GHz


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


def print_configuration():
    print("Configuration")
    print(f"  coupler: Z0 = {C.z0:.0f} ohm, voltage coupling C = "
          f"{C.coupling:.4f} (10 dB), Z0e = {C.z0e:.2f} ohm, "
          f"Z0o = {C.z0o:.2f} ohm")
    print(f"  line: l = {C.length_m*1e3:.3f} mm (quarter wave at "
          f"{F_DESIGN/1e9:.0f} GHz), w = {C.w_m*1e3:.2f} mm, "
          f"h = {C.h_m*1e3:.3f} mm, eps_r = {C.eps_r}")
    print(f"  sweep: 1..10 GHz in 0.25 GHz steps; ports 1 in / 2 through / "
          f"3 isolated / 4 coupled")
    print("  deterministic: closed-form even/odd model, no randomness")


def run_checks(make_plots=True):
    rep = Report()
    print("Microstrip directional coupler 83 - main.py (simulated board; "
          "textbook model, no hardware, no compliance claim)")
    print_configuration()
    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 microstrip line
    rep.section("Microstrip line model")
    z0a = z0_microstrip(0.6e-3, 0.635e-3, 4.4)
    z0b = z0_microstrip(1.2e-3, 0.635e-3, 4.4)
    rep.check("G01", "Z0 falls with trace width; ~50 ohm class on FR4",
              z0b < z0a and 30 < z0a < 80,
              f"Z0(w=0.6mm) = {z0a:.1f} ohm, Z0(w=1.2mm) = {z0b:.1f} ohm")
    rep.metric("z0_0.6mm_ohm", z0a)
    ee_lo = eps_eff_f(1e6, C.w_m, C.h_m, C.eps_r, C.h_m)
    ee_hi = eps_eff_f(1e11, C.w_m, C.h_m, C.eps_r, C.h_m)
    ee0 = eps_eff(C.w_m, C.h_m, C.eps_r)
    rep.check("G02", "effective permittivity disperses with frequency "
              "and stays within (1, eps_r)",
              ee_lo < ee_hi and 1 < ee_lo and ee_hi < C.eps_r
              and abs(ee_lo - ee0) < 1e-6,
              f"ee(1 MHz) = {ee_lo:.3f}, ee(100 GHz) = {ee_hi:.3f}, "
              f"eps_r = {C.eps_r}")
    rep.metric("ee_1MHz", ee_lo)
    rep.metric("ee_100GHz", ee_hi)

    # ============================================ 2 S-params at design
    rep.section("S-parameters at the design frequency (theta = pi/2)")
    s5 = s_params(C, F_DESIGN)
    rep.check("C01", "at 5 GHz: S11 = S31 = 0, S41 = +C (real), "
              "|S21| = sqrt(1-C^2)",
              abs(s5["S11"]) < 1e-9 and abs(s5["S31"]) < 1e-9
              and abs(abs(s5["S41"]) - C.coupling) < 1e-6
              and s5["S41"].real > 0
              and abs(abs(s5["S21"]) - math.sqrt(1 - C.coupling ** 2))
              < 1e-6,
              f"|S11|={abs(s5['S11']):.2e}, |S41|={abs(s5['S41']):.4f}, "
              f"|S21|={abs(s5['S21']):.4f}")
    rep.metric("s41_5GHz", abs(s5["S41"]))
    rep.metric("s21_5GHz", abs(s5["S21"]))

    freqs = np.arange(1e9, 10e9 + 1, 2.5e8)
    cons = []
    for f in freqs:
        s = s_params(C, float(f))
        cons.append(sum(abs(v) ** 2 for v in s.values()))
    rep.check("C02", "power conserved at every frequency "
              "(|S11|^2+|S21|^2+|S31|^2+|S41|^2 = 1)",
              max(abs(c - 1) for c in cons) < 1e-9,
              f"max deviation {max(abs(c - 1) for c in cons):.2e} over "
              f"{len(freqs)} points")

    s3, s7 = s_params(C, 3e9), s_params(C, 7e9)
    rep.check("C03", "coupling |S41| peaks at the design frequency",
              abs(s5["S41"]) > abs(s3["S41"]) and abs(s5["S41"]) > abs(s7["S41"]),
              f"|S41| 3 GHz {abs(s3['S41']):.3f} < 5 GHz "
              f"{abs(s5['S41']):.3f}, 7 GHz {abs(s7['S41']):.3f}")

    # ============================================ 3 directivity / IL
    rep.section("Directivity and insertion loss")
    d4 = C.directivity_db(4.0e9)
    d6 = C.directivity_db(6.0e9)
    rep.check("D01", "directivity > 30 dB within +/-20% of center",
              d4 > 30 and d6 > 30,
              f"D(4 GHz) = {d4:.1f} dB, D(6 GHz) = {d6:.1f} dB")
    rep.metric("directivity_4GHz_db", d4)

    il5 = C.insertion_loss_db(F_DESIGN)
    il2 = C.insertion_loss_db(2e9)
    il8 = C.insertion_loss_db(8e9)
    expect_il = -10 * math.log10(1 - C.coupling ** 2)
    rep.check("I01", "IL at center = -10log10(1-C^2) and is the band "
              "maximum (off-center IL drops)",
              abs(il5 - expect_il) < 1e-9 and il2 < il5 and il8 < il5,
              f"IL(5 GHz) = {il5:.3f} dB (expected {expect_il:.3f}), "
              f"IL(2 GHz) = {il2:.3f} dB, IL(8 GHz) = {il8:.3f} dB")
    rep.metric("il_5GHz_db", il5)
    rep.metric("il_8GHz_db", il8)

    # ============================================ 4 frequency behavior
    rep.section("Frequency sweep behavior")
    th = [C.theta(float(f)) for f in freqs]
    rep.check("F01", "electrical length theta(f) rises monotonically and "
              "hits pi/2 at 5 GHz",
              all(a < b for a, b in zip(th, th[1:]))
              and abs(C.theta(F_DESIGN) - math.pi / 2) < 0.01,
              f"theta(1 GHz) = {th[0]:.3f} rad -> theta(10 GHz) = "
              f"{th[-1]:.3f} rad; theta(5 GHz) = {C.theta(F_DESIGN):.4f}")

    if make_plots:
        _make_figures(img_dir, freqs, C)

    ok = all(p for _cid, p in rep.results)
    if ok:
        return rep.results, rep.metrics, True
    return rep.results, rep.metrics, False


def _make_figures(img_dir, freqs, C):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    s41 = [abs(s_params(C, float(f))["S41"]) for f in freqs]
    s21 = [abs(s_params(C, float(f))["S21"]) for f in freqs]
    s11 = [abs(s_params(C, float(f))["S11"]) for f in freqs]
    s31 = [abs(s_params(C, float(f))["S31"]) for f in freqs]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(freqs / 1e9, [20 * math.log10(max(x, 1e-12)) for x in s41],
            label="|S41| coupled", lw=2)
    ax.plot(freqs / 1e9, [20 * math.log10(max(x, 1e-12)) for x in s21],
            label="|S21| through", lw=2)
    ax.plot(freqs / 1e9, [20 * math.log10(max(x, 1e-12)) for x in s11],
            label="|S11| return", lw=1)
    ax.plot(freqs / 1e9, [20 * math.log10(max(x, 1e-12)) for x in s31],
            label="|S31| isolated", lw=1)
    ax.axvline(5.0, color="gray", ls="--", lw=1)
    ax.set_xlabel("frequency (GHz)")
    ax.set_ylabel("magnitude (dB)")
    ax.set_title("10 dB microstrip coupler, 1-10 GHz sweep")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "coupler_sparams.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
