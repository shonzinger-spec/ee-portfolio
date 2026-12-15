"""RF LC matching network synthesis - validation script.

Synthesizes L, Pi and T matching networks from a highly reactive
antenna-like load (30 + j40 ohm at 2.4 GHz) to 50 ohm in closed form,
verifies each input impedance with the independent evaluators, and
maps VSWR curves over 2.0-2.8 GHz.  One PASS/FAIL line per check,
METRIC lines for the README, figure into docs/img/.

    python3 main.py

Everything is algebra on textbook formulas; no component was measured,
no hardware exists, no compliance claim.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from matcher import (build_l, build_pi, build_t, series_component,
                     series_reactance, shunt_component, shunt_susceptance,
                     solve_l, solve_pi, solve_t, vswr, vswr_curve, z_in_l,
                     z_in_pi, z_in_t)  # noqa: E402

F0 = 2.4e9
Z0 = 50.0
Z_LOAD = complex(30.0, 40.0)     # antenna-like, highly reactive
RV_PI = 20.0                     # < min(Z0, 1/G)
RV_T = 150.0                     # > max(R_L, Z0)

NL = build_l(Z_LOAD, Z0, F0)
NP_ = build_pi(Z_LOAD, Z0, RV_PI, F0)
NT = build_t(Z_LOAD, Z0, RV_T, F0)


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
    print(f"  load: Z_L = {Z_LOAD.real:.0f} + j{Z_LOAD.imag:.0f} ohm at "
          f"{F0/1e9:.1f} GHz (antenna-like, highly reactive); target "
          f"Z0 = {Z0:.0f} ohm")
    print(f"  topologies: L (series-first), Pi (R_v = {RV_PI:.0f} ohm), "
          f"T (R_v = {RV_T:.0f} ohm)")
    print("  sweep: 2.0..2.8 GHz; deterministic closed-form algebra, "
          "no randomness")


def run_checks(make_plots=True):
    rep = Report()
    print("RF LC matching network synthesis 81 - main.py (algebraic "
          "model; no measured data, no hardware)")
    print_configuration()
    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 L-match
    rep.section("L-match synthesis (series-first, R_L < Z0)")
    s = solve_l(Z_LOAD, Z0)
    z_l = z_in_l(s["x_series"], s["b_shunt"], Z_LOAD, s["series_first"])
    rep.check("L01", "L-network input impedance at 2.4 GHz = 50 ohm",
              abs(z_l - Z0) < 1e-9,
              f"Z_in = {z_l.real:.9f} + j{z_l.imag:.2e} ohm")
    rep.metric("l_zin_err", abs(z_l - Z0))
    q_expect = math.sqrt(Z0 / Z_LOAD.real - 1.0)
    rep.check("L02", "loaded Q matches sqrt(Z0/R_L - 1)",
              abs(s["q"] - q_expect) < 1e-12,
              f"Q = {s['q']:.6f} (expected {q_expect:.6f})")
    rep.metric("l_q", s["q"])
    ks = series_component(s["x_series"], F0)
    kb = shunt_component(s["b_shunt"], F0)
    rep.check("L03", "series element capacitive, shunt element capacitive "
              "for this load, both finite",
              ks[0] == "C" and kb[0] == "C" and ks[1] > 0 and kb[1] > 0,
              f"series {ks[0]} = {ks[1]*1e12:.3f} pF, shunt {kb[0]} = "
              f"{kb[1]*1e12:.3f} pF")
    rep.metric("l_series_pF", ks[1] * 1e12)
    rep.metric("l_shunt_pF", kb[1] * 1e12)

    # ============================================ 2 Pi-match
    rep.section("Pi-match synthesis (R_v = 20 ohm virtual resistance)")
    sp = solve_pi(Z_LOAD, Z0, RV_PI)
    z_p = z_in_pi(sp["b_src"], sp["x_series"], sp["b_load"], Z_LOAD)
    rep.check("P01", "Pi-network input impedance at 2.4 GHz = 50 ohm",
              abs(z_p - Z0) < 1e-9,
              f"Z_in = {z_p.real:.9f} + j{z_p.imag:.2e} ohm")
    rep.metric("pi_zin_err", abs(z_p - Z0))
    q2_expect = math.sqrt(Z0 / RV_PI - 1.0)
    rep.check("P02", "source-side Q matches sqrt(Z0/R_v - 1)",
              abs(sp["q2"] - q2_expect) < 1e-12,
              f"q2 = {sp['q2']:.6f} (expected {q2_expect:.6f})")
    g = Z_LOAD.real / abs(Z_LOAD) ** 2
    u_expect = math.sqrt(RV_PI / g - RV_PI ** 2)
    rep.check("P03", "load-side transform u matches sqrt(R_v/G - R_v^2)",
              abs(sp["u"] - u_expect) < 1e-12,
              f"u = {sp['u']:.6f} ohm (expected {u_expect:.6f})")

    # ============================================ 3 T-match
    rep.section("T-match synthesis (R_v = 150 ohm virtual resistance)")
    st = solve_t(Z_LOAD, Z0, RV_T)
    z_t = z_in_t(st["x_src"], st["b_shunt"], st["x_load"], Z_LOAD)
    rep.check("T01", "T-network input impedance at 2.4 GHz = 50 ohm",
              abs(z_t - Z0) < 1e-9,
              f"Z_in = {z_t.real:.9f} + j{z_t.imag:.2e} ohm")
    rep.metric("t_zin_err", abs(z_t - Z0))
    q1_expect = math.sqrt(RV_T / Z_LOAD.real - 1.0)
    rep.check("T02", "load-side series arm absorbs X_L: X2 + X_L = q1 R_L",
              abs(st["q1"] - q1_expect) < 1e-12
              and abs(st["x_load"] + Z_LOAD.imag - st["q1"] * Z_LOAD.real)
              < 1e-9,
              f"X2 = {st['x_load']:.4f} ohm, X2 + X_L = "
              f"{st['x_load'] + Z_LOAD.imag:.4f} = q1*R_L = "
              f"{st['q1'] * Z_LOAD.real:.4f}")

    # ============================================ 4 VSWR
    rep.section("VSWR at the design frequency")
    v_l = vswr(z_l, Z0)
    v_p = vswr(z_p, Z0)
    v_t = vswr(z_t, Z0)
    rep.check("V01", "VSWR < 1.0001 at 2.4 GHz for L, Pi and T",
              v_l < 1.0001 and v_p < 1.0001 and v_t < 1.0001,
              f"L {v_l:.2e}, Pi {v_p:.2e}, T {v_t:.2e}")
    v_bare = vswr(Z_LOAD, Z0)
    g_bare = abs((Z_LOAD - Z0) / (Z_LOAD + Z0))
    rep.check("V02", "bare-load VSWR = (1+|G|)/(1-|G|) with |G| = 0.5 "
              "-> 3.0",
              abs(v_bare - 3.0) < 1e-9 and abs(g_bare - 0.5) < 1e-12,
              f"VSWR(Z_L) = {v_bare:.6f}, |Gamma| = {g_bare:.6f}")
    rep.metric("vswr_bare", v_bare)

    # ============================================ 5 VSWR sweep
    rep.section("VSWR vs frequency, 2.0-2.8 GHz")
    freqs = np.arange(2.0e9, 2.8e9 + 1, 0.025e9)
    curve_l = vswr_curve(NL.z_in, freqs, Z0)
    curve_p = vswr_curve(NP_.z_in, freqs, Z0)
    curve_t = vswr_curve(NT.z_in, freqs, Z0)
    imin = int(np.argmin(curve_p))
    rep.check("S01", "Pi VSWR minimum lands on 2.4 GHz and is < 1.01",
              abs(freqs[imin] - F0) < 1e6 and curve_p[imin] < 1.01,
              f"argmin {freqs[imin]/1e9:.3f} GHz, VSWR_min = "
              f"{curve_p[imin]:.6f}")
    rep.metric("pi_vswr_min", curve_p[imin])
    rep.check("S02", "VSWR rises monotonically away from design on both "
              "sides (L network)",
              all(a > b for a, b in zip(curve_l[:imin], curve_l[1:imin+1]))
              and all(a < b for a, b in zip(curve_l[imin:], curve_l[imin+1:])),
              f"VSWR(2.0) = {curve_l[0]:.3f}, VSWR(2.4) = "
              f"{curve_l[imin]:.2e}, VSWR(2.8) = {curve_l[-1]:.3f}")
    rep.metric("l_vswr_2GHz", curve_l[0])
    rep.metric("l_vswr_2p8GHz", curve_l[-1])
    rep.check("S03", "physical L/C laws off-center: X_L(2f0) = 2 X_L(f0), "
              "X_C(2f0) = X_C(f0)/2, B_C(2f0) = 2 B_C(f0), "
              "B_L(2f0) = B_L(f0)/2",
              abs(series_reactance(10.0, 2 * F0, F0) - 20.0) < 1e-12
              and abs(series_reactance(-10.0, 2 * F0, F0) + 5.0) < 1e-12
              and abs(shunt_susceptance(0.01, 2 * F0, F0) - 0.02) < 1e-15
              and abs(shunt_susceptance(-0.01, 2 * F0, F0) + 0.005) < 1e-15,
              f"X_L(2f0) = {series_reactance(10.0, 2*F0, F0):.1f}, "
              f"X_C(2f0) = {series_reactance(-10.0, 2*F0, F0):.1f}, "
              f"B_C(2f0) = {shunt_susceptance(0.01, 2*F0, F0):.4f}, "
              f"B_L(2f0) = {shunt_susceptance(-0.01, 2*F0, F0):.5f}")

    if make_plots:
        _make_figure(img_dir, freqs, curve_l, curve_p, curve_t)

    ok = all(p for _cid, p in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, freqs, curve_l, curve_p, curve_t):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.semilogy(freqs / 1e9, curve_l, label="L-match", lw=2)
    ax.semilogy(freqs / 1e9, curve_p, label="Pi-match", lw=2)
    ax.semilogy(freqs / 1e9, curve_t, label="T-match", lw=2)
    ax.semilogy(freqs / 1e9, [vswr(Z_LOAD, Z0)] * len(freqs), "k--",
                label="bare load (3.0)", lw=1)
    ax.axvline(F0 / 1e9, color="gray", ls=":", lw=1)
    ax.set_xlabel("frequency (GHz)")
    ax.set_ylabel("VSWR")
    ax.set_title("50 ohm match of 30+j40 ohm load at 2.4 GHz - VSWR curves")
    ax.legend()
    ax.grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(img_dir / "vswr_curves.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
