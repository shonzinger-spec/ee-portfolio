"""Silicon photonics MZI modulator (carrier-plasma dispersion) - validation.

Evaluates the Soref-Bennett plasma-dispersion coefficients, the MZI
phase shift and insertion loss, the DC transfer and modulation depth,
the carrier-lifetime-limited RF response, and the chirp factor.
One PASS/FAIL line per check, METRIC lines for the README, figure into
docs/img/.

    python3 main.py

Everything is simulation with textbook coefficients: no silicon chip,
no PDK data, no hardware - nothing here is a claim about a real device.
"""

from __future__ import annotations

import cmath
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from photonics import MZI, chirp_factor, delta_alpha_cm, delta_n, \
    henry_factor, modulation_depth  # noqa: E402
from photonics.plasma import K0  # noqa: E402

M = MZI()   # L=1 mm, C=1e17 cm^-3/V, tau=10 ns, quadrature bias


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
    print(f"  MZI: one 1 mm phase-shifter arm, quadrature bias pi/2, "
          f"lambda 1550 nm, C = {M.C_cm3_per_V:.1e} cm^-3/V, "
          f"carrier lifetime tau = {M.tau_s*1e9:.0f} ns")
    print("  plasma model (Soref-Bennett): dn = -(8.8e-22 dN + 8.5e-18 "
          "dN^0.8); dalpha = 8.5e-18 dN + 6.2e-18 dN^0.8 cm^-1")
    print("  deterministic: closed-form + FFT, no randomness")


def run_checks(make_plots=True):
    rep = Report()
    print("SiPh MZI modulator 85 - main.py (simulated device; textbook "
          "model, no hardware, no PDK claim)")
    print_configuration()
    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 plasma dispersion
    rep.section("Carrier-plasma dispersion (Soref-Bennett)")
    dn1 = delta_n(1e18)
    expect_dn = -(8.8e-22 * 1e18 + 8.5e-18 * 1e18 ** 0.8)
    rep.check("C01", "dn(1e18 cm^-3) matches the plasma formula",
              abs(dn1 - expect_dn) < 1e-15 and dn1 < 0,
              f"dn = {dn1:.4e} (expected {expect_dn:.4e})")
    rep.metric("dn_1e18", dn1)

    dphi1 = M.phase_shift(1.0)
    expect_dphi = K0 * delta_n(M.delta_N(1.0)) * M.L_m
    rep.check("C02", "phase shift per volt = k0*dn*L (negative)",
              abs(dphi1 - expect_dphi) < 1e-12 and dphi1 < 0,
              f"{dphi1:.4f} rad/V (expected {expect_dphi:.4f})")
    rep.metric("dphi_per_V_rad", dphi1)

    loss1 = M.loss_db(1.0)
    expect_loss = 4.343 * delta_alpha_cm(1e17) * 0.1
    rep.check("C03", "insertion-loss penalty = 4.343*dalpha*L_cm (positive)",
              abs(loss1 - expect_loss) / expect_loss < 1e-9 and loss1 > 0,
              f"{loss1:.3f} dB/V (expected {expect_loss:.3f})")
    rep.metric("loss_dB_per_V", loss1)

    # ============================================ 2 DC transfer
    rep.section("MZI DC transfer, modulation depth, insertion loss")
    p_q = M.power(0.0)
    rep.check("M01", "quadrature bias gives P_out = P_in/2",
              abs(p_q - 0.5) < 1e-9, f"P(0 V) = {p_q:.6f} (P_in = 1)")
    v = np.linspace(-1.0, 1.0, 2001)
    p = M.transfer(v)
    md = modulation_depth(p)
    rep.check("M02", "modulation depth over +/-1 V swing >= 0.95",
              md >= 0.95, f"MD = {md:.4f}")
    rep.metric("md_dc", md)
    p_min = float(p.min())
    rep.check("X01", "extinction at the null is deep",
              p_min < 1e-3, f"P_min = {p_min:.2e}")
    rep.metric("p_min", p_min)

    il = M.loss_db(0.5)
    phi05 = M.bias_phase + M.phase_shift(0.5)
    p_lossless = abs(0.5 * (cmath.exp(1j * phi05) + 1.0)) ** 2
    rep.check("M03", "insertion loss at 0.5 V bias reduces output below "
              "the lossless transfer at the same phase",
              il > 0 and M.power(0.5) < p_lossless,
              f"IL {il:.3f} dB, P(0.5 V) = {M.power(0.5):.4f} < lossless "
              f"{p_lossless:.4f}")
    rep.metric("il_0.5V_dB", il)

    # ============================================ 3 dynamic RF response
    rep.section("Dynamic free-carrier response (lifetime low-pass)")
    f_lo, f_hi = 1e7, 1e9
    md_lo, _ = M.rf_response(f_lo, 0.5, 0.1)
    md_hi, _ = M.rf_response(f_hi, 0.5, 0.1)
    analytic = math.sqrt(1 + (2 * math.pi * f_lo * M.tau_s) ** 2) / \
        math.sqrt(1 + (2 * math.pi * f_hi * M.tau_s) ** 2)
    rep.check("D01", "MD(1 GHz)/MD(10 MHz) matches the first-order "
              "low-pass ratio (small-signal drive)",
              abs(md_hi / md_lo - analytic) / analytic < 0.15,
              f"measured {md_hi/md_lo:.3f}, analytic {analytic:.3f}")
    rep.metric("md_10MHz", md_lo)
    rep.metric("md_1GHz", md_hi)

    sweep = [1e6, 1e7, 1e8, 1e9, 1e10]
    mds = [M.rf_response(f, 0.5, 0.5)[0] for f in sweep]
    rep.check("D02", "modulation depth strictly decreases with RF frequency",
              all(a > b for a, b in zip(mds, mds[1:])),
              " -> ".join(f"{m:.2e}" for m in mds))

    # ============================================ 4 chirp
    rep.section("Chirp factor")
    fs = 2e11
    n = 8192
    t = np.arange(n) / fs
    f_rf = 5e9
    v_t = 0.5 * np.sin(2 * math.pi * f_rf * t)
    phi = M.bias_phase + np.array([M.phase_shift(x) for x in v_t])
    e_pure = 0.5 * (np.exp(1j * phi) + 1.0)
    p_pure = np.abs(e_pure) ** 2
    ch_pure = chirp_factor(phi, p_pure, 1.0 / fs)
    rep.check("CH01", "pure-phase single-arm MZI at quadrature: chirp = -1",
              abs(ch_pure + 1.0) < 0.05, f"alpha_H = {ch_pure:.4f}")
    rep.metric("chirp_pure", ch_pure)

    dn_t = np.array([M.delta_N(x) for x in v_t])
    loss = np.array([4.343 * delta_alpha_cm(x) * M.L_m * 100 for x in dn_t])
    e_loss = 0.5 * (np.exp(1j * phi) * np.exp(-loss / (2 * 8.685889638))
                    + 1.0)
    ch_loss = chirp_factor(phi, np.abs(e_loss) ** 2, 1.0 / fs)
    rep.check("CH02", "carrier-plasma absorption shifts the chirp away "
              "from the pure-phase value",
              abs(ch_loss - ch_pure) > 0.002,
              f"with absorption alpha_H = {ch_loss:.4f} vs {ch_pure:.4f}")
    rep.metric("chirp_with_loss", ch_loss)

    h1, h2 = henry_factor(1e17), henry_factor(1e18)
    rep.check("H01", "material Henry factor grows with carrier density",
              h2 > h1 > 0, f"alpha_H(1e17) = {h1:.3e}, "
              f"alpha_H(1e18) = {h2:.3e}")
    rep.metric("henry_1e17", h1)
    rep.metric("henry_1e18", h2)

    if make_plots:
        _make_figure(img_dir, v, p, sweep, mds)

    ok = all(p for _cid, p in rep.results)
    if ok:
        return rep.results, rep.metrics, True
    return rep.results, rep.metrics, False


def _make_figure(img_dir, v, p, sweep, mds):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2))
    axes[0].plot(v, p, color="tab:blue")
    axes[0].set_xlabel("drive voltage (V)")
    axes[0].set_ylabel("P_out / P_in")
    axes[0].set_title("MZI DC transfer at quadrature bias")
    axes[0].grid(alpha=0.3)
    axes[1].loglog(sweep, mds, "o-", color="tab:red")
    axes[1].set_xlabel("RF frequency (Hz)")
    axes[1].set_ylabel("modulation depth")
    axes[1].set_title(f"Carrier-lifetime rolloff (tau = {M.tau_s*1e9:.0f} ns)")
    axes[1].grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(img_dir / "mzi_transfer_and_rf.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
