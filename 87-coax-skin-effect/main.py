"""Coaxial cable high-frequency skin-effect model - validation script.

Builds an RG-58-like distributed-parameter cable (a=0.5 mm, b=1.75 mm,
PE dielectric), computes the frequency-dependent skin-effect resistance,
dielectric conductance, propagation constant and transfer function, and
propagates transient pulses through it in the frequency domain, checking
rise-time degradation.  One PASS/FAIL line per check, METRIC lines for
the README, figures into docs/img/.

    python3 main.py

Everything is simulation with textbook formulas and generic cable
constants: no cable was measured, no hardware exists, no compliance
claim.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from scipy.special import erf as _erf  # noqa: E402

from coax import Cable, R_dc_per_m, alpha_db_per_m, conductor_R_per_m, \
    gaussian_pulse, propagate, rise_time_10_90, skin_depth, z0  # noqa: E402

CABLE = Cable()
FS = 40e9          # sample rate for the pulse sims
N = 16384
T0 = 100e-9        # pulse center; 50 m of cable delays ~250 ns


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
    print(f"  cable: a={CABLE.a_m*1e3:.2f} mm, b={CABLE.b_m*1e3:.2f} mm, "
          f"eps_r={CABLE.eps_r}, tan_delta={CABLE.tan_delta:g}, copper "
          f"rho={CABLE.rho:g} ohm m")
    print(f"  pulse sims: {N} points at {FS/1e9:.0f} GS/s; lengths "
          f"1/10/50 m; 1 ns and 10 ns edges")
    print("  deterministic: closed-form models + FFT, no randomness")


def _edge_pulse(rise_s: float):
    """Gaussian pulse whose rising edge has the given 10-90% rise time
    (10-90 of a Gaussian edge = 1.687 * sigma)."""
    sigma = rise_s / 1.6867
    y, _t = gaussian_pulse(N, FS, T0, sigma)
    return y, _t


def run_checks(make_plots=True):
    rep = Report()
    print("Coax skin-effect transmission line 87 - main.py (simulated cable; "
          "textbook models, no hardware, no compliance claim)")
    print_configuration()
    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 skin effect
    rep.section("Skin-effect conductor model")
    d1, d2 = skin_depth(1e6), skin_depth(1e9)
    rep.check("K01", "skin depth falls as 1/sqrt(f): delta(1 MHz)/delta(1 GHz)"
              " = sqrt(1000)",
              abs(d1 / d2 - math.sqrt(1000.0)) < 1e-9,
              f"{d1*1e6:.2f} um vs {d2*1e6:.3f} um, ratio {d1/d2:.2f}")
    rep.metric("skin_depth_1MHz_um", d1 * 1e6)
    rep.metric("skin_depth_1GHz_um", d2 * 1e6)

    r1, r2 = conductor_R_per_m(1e7, CABLE.a_m), conductor_R_per_m(1e9, CABLE.a_m)
    rep.check("K02", "R'(f) grows as sqrt(f) in the skin regime",
              abs(r2 / r1 - 10.0) / 10.0 < 0.02,
              f"R'(10 MHz)={r1:.4f} ohm/m, R'(1 GHz)={r2:.3f} ohm/m, "
              f"ratio {r2/r1:.2f} (sqrt(100)=10)")
    rep.metric("R_10MHz_ohm_m", r1)
    rep.metric("R_1GHz_ohm_m", r2)

    r_dc = R_dc_per_m(CABLE.a_m)
    r_lo = conductor_R_per_m(1e3, CABLE.a_m)
    rep.check("K03", "R'(1 kHz) recovers the DC value",
              abs(r_lo - r_dc) / r_dc < 0.01,
              f"R'(1 kHz)={r_lo:.5f} vs R_dc={r_dc:.5f} ohm/m")
    rep.metric("R_dc_ohm_m", r_dc)

    # ============================================ 2 line parameters
    rep.section("Telegrapher parameters")
    z_lo = z0(CABLE, 1e6)
    rep.check("T01", "Z0 ~ 50 ohm in the quasi-TEM regime (1 MHz)",
              abs(abs(z_lo) - 50.0) / 50.0 < 0.01,
              f"|Z0(1 MHz)| = {abs(z_lo):.2f} ohm")
    rep.metric("z0_ohm", abs(z_lo))

    f0 = 1e9
    g_full = CABLE.gamma(f0)
    z0f = abs(CABLE.z0(f0))
    approx = (CABLE.R_per_m(f0) / (2 * z0f)
              + CABLE.G_per_m(f0) * z0f / 2.0)
    rep.check("T02", "alpha(1 GHz) matches first-order R/2Z0 + GZ0/2",
              abs(g_full.real - approx) / approx < 0.05,
              f"full {g_full.real:.5f} Np/m vs approx {approx:.5f} Np/m "
              f"({alpha_db_per_m(CABLE, f0):.3f} dB/m)")
    rep.metric("alpha_1GHz_db_m", alpha_db_per_m(CABLE, f0))

    g1, g2 = CABLE.G_per_m(1e9), CABLE.G_per_m(1e8)
    rep.check("D01", "dielectric conductance G'(f) is linear in f",
              g2 > 0 and abs(g1 / g2 - 10.0) < 1e-9,
              f"G'(1 GHz)={g1:.3e} S/m, G'(100 MHz)={g2:.3e} S/m")
    rep.metric("G_1GHz_S_m", g1)

    # ============================================ 3 pulse propagation
    rep.section("Transient pulse degradation over the cable")
    l = 10.0
    h = CABLE.H(f0, l)
    att_db = -20 * math.log10(max(abs(h), 1e-300))
    expect_db = alpha_db_per_m(CABLE, f0) * l
    rep.check("P01", "|H(1 GHz, 10 m)| = exp(-alpha*l)",
              abs(att_db - expect_db) < 0.01,
              f"{att_db:.3f} dB over {l:.0f} m (expected {expect_db:.3f})")
    rep.metric("att_1GHz_10m_db", att_db)

    y1, _t = _edge_pulse(1e-9)
    rise_in = rise_time_10_90(y1, FS)
    y_out = propagate(y1, FS, CABLE, 50.0)
    rise_out = rise_time_10_90(y_out, FS)
    rep.check("P02", "1 ns pulse through 50 m rises much slower at the far end",
              rise_out > 1.3 * rise_in,
              f"rise {rise_in*1e9:.3f} ns -> {rise_out*1e9:.3f} ns over 50 m")
    rep.metric("rise_in_ns", rise_in * 1e9)
    rep.metric("rise_out_50m_ns", rise_out * 1e9)

    rises = []
    for lm in (1.0, 10.0, 50.0):
        yo = propagate(y1, FS, CABLE, lm)
        rises.append(rise_time_10_90(yo, FS))
    rep.check("P03", "rise-time degradation grows with cable length",
              all(a < b for a, b in zip(rises, rises[1:])) and rises[0] > rise_in,
              " -> ".join(f"{r*1e9:.2f} ns" for r in rises))
    for lm, r_ in zip((1, 10, 50), rises):
        rep.metric(f"rise_1ns_{lm}m_ns", r_ * 1e9)

    y10, _t = _edge_pulse(10e-9)
    rise10_in = rise_time_10_90(y10, FS)
    rise10_out = rise_time_10_90(propagate(y10, FS, CABLE, l), FS)
    rise_out_10m = rise_time_10_90(propagate(y1, FS, CABLE, l), FS)
    rel1 = (rise_out_10m - rise_in) / rise_in
    rel10 = (rise10_out - rise10_in) / rise10_in
    rep.check("P04", "relative rise-time degradation of a 10 ns pulse over "
              "10 m is far below that of a 1 ns pulse (skin effect is "
              "frequency-dependent)",
              rel10 < 0.5 * rel1,
              f"1 ns pulse: +{100*rel1:.1f}%; 10 ns pulse: +{100*rel10:.1f}%")
    rep.metric("rise_10ns_out_ns", rise10_out * 1e9)

    y_out10 = propagate(y1, FS, CABLE, l)
    peak_ratio = float(y_out10.max() / y1.max())
    rep.check("P05", "pulse peak after 10 m is attenuated but not destroyed",
              0.3 * abs(CABLE.H(f0, l)) <= peak_ratio <= 1.0,
              f"peak ratio {peak_ratio:.3f} (|H(1 GHz)| = "
              f"{abs(CABLE.H(f0, l)):.3f})")
    rep.metric("peak_ratio_10m", peak_ratio)

    if make_plots:
        _make_figures(img_dir, y1, y_out, FS)

    ok = all(p for _cid, p in rep.results)
    if ok:
        return rep.results, rep.metrics, True
    return rep.results, rep.metrics, False


def _make_figures(img_dir, y_in, y_out, fs):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2))
    t = np.arange(len(y_in)) / fs * 1e9
    axes[0].plot(t, y_in, label="input (1 ns edge)")
    axes[0].plot(t, y_out, label="output after 10 m")
    axes[0].set_xlabel("time (ns)")
    axes[0].set_ylabel("amplitude")
    axes[0].set_title("Pulse through 10 m of cable: delayed, attenuated, "
                      "slower edge")
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    freqs = np.logspace(5, 10, 200)
    att = [alpha_db_per_m(CABLE, f) for f in freqs]
    axes[1].loglog(freqs, att, color="tab:blue")
    axes[1].set_xlabel("frequency (Hz)")
    axes[1].set_ylabel("attenuation (dB/m)")
    axes[1].set_title("Skin-effect attenuation ~ sqrt(f) plus dielectric "
                      "loss ~ f")
    axes[1].grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(img_dir / "pulse_and_attenuation.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
