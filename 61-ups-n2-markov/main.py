"""UPS N+2 redundant Markov reliability 61 - validation script.

CTMC of M = N+2 UPS modules (N needed): failure rate (M-k) lambda from
state k, single-crew repair mu.  Solves the exact steady state and
reports the exact probability of complete data-center power failure
(mass on k >= 3), plus redundancy and MTTR sensitivity and the
battery-vs-blackout probability.  One PASS/FAIL per check, METRIC lines.

    python3 main.py

Illustrative disclosed MTBF/MTTR inputs - no real reliability database,
no Tier classification claim.  Deterministic linear algebra.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from upsrel import (Params, blackout_exceed_prob, build_Q,
                    closed_form_p_down, p_down, single_module_unavailability,
                    steady_state)  # noqa: E402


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
    q = build_Q(p)
    pi = steady_state(q)
    pd, _ = p_down(p)
    pd_cf = closed_form_p_down(p)

    print("UPS N+2 Markov reliability 61 - main.py (CTMC, exact steady "
          "state; illustrative MTBF/MTTR, no Tier claim)")
    print("Configuration")
    print(f"  N = {p.n_needed}, +{p.extra} -> M = {p.m} modules, need "
          f"{p.n_needed} working (system down at k >= {p.fail_from})")
    print(f"  UPS module MTBF {p.mtbf_h:.0f} h, MTTR {p.mttr_h:.0f} h -> "
          f"lambda {p.lam:.3e}/h, mu {p.mu:.3f}/h "
          f"(disclosed illustrative table, ups_module entry)")
    print(f"  battery {p.battery_h*60:.0f} min vs mean blackout "
          f"{p.mean_outage_h*60:.0f} min (exponential)")
    print("  deterministic: exact linear solve, no randomness")

    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 chain structure
    rep.section("CTMC structure and steady state")
    rep.check("G01", f"Q is {p.m+1}x{p.m+1} with zero row sums",
              q.shape == (p.m + 1, p.m + 1)
              and np.allclose(q.sum(axis=1), 0, atol=1e-15),
              f"shape {q.shape}, max |row sum| "
              f"{np.max(np.abs(q.sum(axis=1))):.2e}")
    rep.check("R01", "pi Q = 0 and sum pi = 1",
              np.allclose(pi @ q, 0, atol=1e-12)
              and abs(pi.sum() - 1) < 1e-12,
              f"max |pi Q| {np.max(np.abs(pi @ q)):.2e}, sum "
              f"{pi.sum():.12f}")
    rep.check("A01", "single module unavailability = lambda/(lambda+mu)",
              abs(single_module_unavailability(p)
                  - p.lam / (p.lam + p.mu)) < 1e-15
              and single_module_unavailability(p) < 1e-4,
              f"u = {single_module_unavailability(p):.3e}")

    # ============================================ 2 exact failure probability
    rep.section("Exact probability of complete power failure (k >= 3)")
    rep.check("N01", "matrix steady state matches birth-death product "
              "form (< 1e-6 rel, float-noise floor)",
              abs(pd - pd_cf) / pd_cf < 1e-6,
              f"matrix {pd:.6e} vs closed form {pd_cf:.6e}")
    rep.metric("p_down", pd)
    rep.check("N02", "N+2 failure probability < 1e-10 (highly available)",
              pd < 1e-10, f"P_down = {pd:.3e}")
    # redundancy monotonicity
    p_n1 = Params(n_needed=p.n_needed, extra=1)
    p_n = Params(n_needed=p.n_needed, extra=0)
    pd_n1, _ = p_down(p_n1)
    pd_n, _ = p_down(p_n)
    rep.check("N03", "more redundancy -> lower P_down (N < N+1 < N+2)",
              pd < pd_n1 < pd_n,
              f"P(N) {pd_n:.2e} > P(N+1) {pd_n1:.2e} > P(N+2) {pd:.2e}")
    # MTTR sensitivity: P_down ~ (lambda/mu)^3 scaling
    p_slow = Params(n_needed=p.n_needed, extra=p.extra,
                    mttr_h=p.mttr_h * 6)
    pd_slow, _ = p_down(p_slow)
    ratio = pd_slow / pd
    rep.check("M01", "6x MTTR -> P_down up by ~6^3 = 216x (within 2x)",
              100 < ratio < 450,
              f"ratio {ratio:.1f} (expect ~216)")
    rep.metric("mttr_sensitivity_ratio", ratio)

    # ============================================ 3 blackout / battery
    rep.section("Utility blackout vs battery autonomy")
    pb = blackout_exceed_prob(p)
    import math
    rep.check("B01", "P(blackout > battery) = exp(-T_bat/mean) exactly",
              abs(pb - math.exp(-p.battery_h / p.mean_outage_h)) < 1e-15
              and abs(pb - math.exp(-0.5)) < 1e-15,
              f"P = {pb:.6f} (exp(-0.5) = {math.exp(-0.5):.6f})")
    rep.metric("blackout_exceed_prob", pb)
    rep.check("B02", "power failure during a blackout = P_down * "
              "P(blackout > battery) (UPS down AND no ride-through)",
              abs(pd * pb - pd * math.exp(-p.battery_h / p.mean_outage_h))
              < 1e-20,
              f"P_fail_during_blackout = {pd*pb:.3e}")

    if make_plots:
        _make_figure(img_dir, p, pi, pd_n, pd_n1, pd)

    ok = all(pp for _cid, pp in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, p, pi, pd_n, pd_n1, pd):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))
    ks = np.arange(p.m + 1)
    colors = ["tab:green" if k < p.fail_from else "tab:red" for k in ks]
    ax1.bar(ks, pi, color=colors)
    ax1.set_yscale("log")
    ax1.set_xlabel("failed modules k")
    ax1.set_ylabel("steady-state probability")
    ax1.set_title(f"CTMC steady state, M={p.m} (red = system down, "
                  f"P={pd:.2e})")
    ax1.grid(alpha=0.3, which="both")
    labels = ["N", "N+1", "N+2"]
    vals = [pd_n, pd_n1, pd]
    ax2.bar(labels, vals, color=["tab:red", "tab:orange", "tab:green"])
    ax2.set_yscale("log")
    ax2.set_ylabel("P(system power failure)")
    ax2.set_title("Redundancy vs exact failure probability")
    for i, v in enumerate(vals):
        ax2.text(i, v, f"{v:.1e}", ha="center", va="bottom", fontsize=8)
    ax2.grid(alpha=0.3, which="both", axis="y")
    fig.tight_layout()
    fig.savefig(img_dir / "markov_reliability.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, pp in _results if pp)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
