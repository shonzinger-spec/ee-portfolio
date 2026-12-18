"""EV pack active balancing 51 - validation script.

100S string with seeded manufacturing mismatch; matrix-switch state
machine moves charge from the highest to the lowest cell each iteration
(switched-cap/flyback abstraction, efficiency eta); passive bleed
baseline for comparison.  One PASS/FAIL per check.

    python3 main.py

Disclosed simulated cells - no battery hardware, no BMS/pack claim.
Deterministic (seeded).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bal import (Params, initial_voltages, iterations_to, pack_energy,
                 run_active, run_passive, step_active, step_passive)  # noqa: E402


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
    v0 = initial_voltages(p)

    print("Pack active balancing 51 - main.py (100S string, max->min "
          "energy moves; simulated cells, no hardware)")
    print("Configuration")
    print(f"  {p.n_cells} cells x {p.c_cell:.0f} Ah, v0 {p.v0} V, "
          f"sigma {p.sigma_v} V, seed {p.seed}")
    print(f"  active: dq = alpha C (V_hi - V_lo), alpha {p.alpha}, "
          f"eta {p.eta}; passive: bleed hi toward v0, beta {p.beta}")
    print(f"  target spread {p.target_spread*1e3:.0f} mV, max_iter "
          f"{p.max_iter}")
    print("  deterministic: seeded RNG, no other randomness")

    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 initial distribution
    rep.section("Initial cell distribution (seeded mismatch)")
    rep.check("G01", "100 cells, initial spread in (0.15, 0.25) V, "
              "min/max pinned to seed",
              p.n_cells == 100 and 0.15 < v0.max() - v0.min() < 0.25
              and abs(v0.min() - 3.6024) < 1e-3
              and abs(v0.max() - 3.8071) < 1e-3,
              f"min {v0.min():.4f} max {v0.max():.4f} "
              f"spread {v0.max()-v0.min():.4f} V")
    rep.check("D01", "determinism: same seed -> identical array",
              np.array_equal(initial_voltages(p), v0), "bitwise equal")

    # ============================================ 2 state machine
    rep.section("Matrix-switch state machine (one iteration)")
    vs = np.array([3.6, 3.9, 3.7, 3.5])
    v2, i, j, dq = step_active(vs, p)
    rep.check("S01", "picks argmax as donor, argmin as receiver; dq = "
              "alpha C (V_hi - V_lo)",
              i == 1 and j == 3 and abs(dq - p.alpha * p.c_cell * 0.4) < 1e-12,
              f"i {i}, j {j}, dq {dq:.4f} Ah")
    d_v = dq / p.c_cell
    rep.check("S02", "donor drops dV, receiver gains eta*dV; spread "
              "shrinks by (1 - alpha(1+eta))",
              abs(v2[1] - (3.9 - d_v)) < 1e-12
              and abs(v2[3] - (3.5 + p.eta * d_v)) < 1e-12
              and abs((v2.max() - v2.min()) - 0.4 * (1 - p.alpha * (1 + p.eta)))
              < 1e-12,
              f"new spread {v2.max()-v2.min():.6f} V")
    e_before = pack_energy(vs, p)
    e_after = pack_energy(v2, p)
    e_formula = p.c_cell * d_v * ((p.eta * 3.5 - 3.9)
                                   + d_v * (1 + p.eta ** 2) / 2)
    rep.check("E01", "single-transfer energy change matches formula "
              "and is negative",
              abs((e_after - e_before) - e_formula) < 1e-9 and e_after < e_before,
              f"dE {e_after-e_before:.6f} vs formula {e_formula:.6f}")

    # ============================================ 3 full runs
    rep.section("Full balancing runs")
    va, ka, ea, sa = run_active(p, record=True)
    rep.check("C01", "active balancing reaches 5 mV spread within "
              "max_iter",
              ka < p.max_iter and va.max() - va.min() <= p.target_spread,
              f"{ka} iterations, final spread "
              f"{(va.max()-va.min())*1e3:.2f} mV")
    rep.metric("active_iters", ka)
    rep.check("C02", "spread non-increasing over the whole run",
              all(sa[k + 1] <= sa[k] + 1e-12 for k in range(len(sa) - 1)),
              f"spread {sa[0]*1e3:.1f} mV -> {sa[-1]*1e3:.2f} mV")
    rep.check("C03", "pack energy non-increasing over the whole run",
              all(ea[k + 1] <= ea[k] + 1e-9 for k in range(len(ea) - 1)),
              f"E {ea[0]:.1f} -> {ea[-1]:.1f}")
    rep.check("C04", "mean cell voltage drift < 5 mV (energy goes to "
              "the low cell, not lost wholesale)",
              abs(va.mean() - v0.mean()) < 0.005,
              f"mean {v0.mean():.4f} -> {va.mean():.4f} V")
    vp, kp = run_passive(p)
    v_a200 = initial_voltages(p)
    for _ in range(200):
        v_a200, *_ = step_active(v_a200, p)
    v_p200 = initial_voltages(p)
    for _ in range(200):
        v_p200, *_ = step_passive(v_p200, p)
    rep.check("X01", "at equal iterations (200) active spread < "
              "passive spread",
              (v_a200.max() - v_a200.min()) < (v_p200.max() - v_p200.min()),
              f"active {(v_a200.max()-v_a200.min())*1e3:.1f} mV < passive "
              f"{(v_p200.max()-v_p200.min())*1e3:.1f} mV")
    rep.check("X02", "passive bleed alone never reaches the 5 mV target "
              "(active moves energy both ways)",
              kp == p.max_iter and vp.max() - vp.min() > p.target_spread,
              f"passive spread after {kp} iters: "
              f"{(vp.max()-vp.min())*1e3:.1f} mV")
    rep.check("X03", "active retains more pack energy than passive at "
              "equal iterations",
              pack_energy(v_a200, p) > pack_energy(v_p200, p),
              f"E active {pack_energy(v_a200,p):.1f} > passive "
              f"{pack_energy(v_p200,p):.1f}")

    if make_plots:
        _make_figure(img_dir, p, sa, ea, v0, va)

    ok = all(pp for _cid, pp in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, p, sa, ea, v0, va):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))
    ax1.hist(v0, bins=20, alpha=0.6, label="initial")
    ax1.hist(va, bins=20, alpha=0.6, label="after active balancing")
    ax1.set_xlabel("cell voltage (V)")
    ax1.set_ylabel("cells")
    ax1.set_title("100S string cell distribution (simulated)")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.semilogy(np.arange(len(sa)), np.array(sa) * 1e3, lw=1.2)
    ax2.axhline(p.target_spread * 1e3, color="r", ls=":", lw=1,
                label="5 mV target")
    ax2.set_xlabel("balancing iteration")
    ax2.set_ylabel("pack spread (mV)")
    ax2.set_title("Active balancing convergence")
    ax2.legend()
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "active_balancing.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, pp in _results if pp)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
