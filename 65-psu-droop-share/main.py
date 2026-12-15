"""Parallel PSU droop load-share 65 - validation script.

Masterless proportional-droop sharing of N server-blade PSUs on a shared
midplane bus.  Checks: analytic steady state, equal current sharing
despite output-R spread, per-PSU droop law, step-load transient (dip
bounded, settles, no oscillation), bus conservation, and hot-unplug of
one PSU with re-sharing.  One PASS/FAIL per check, METRIC lines, figure.

    python3 main.py

Averaged simulation of a disclosed textbook droop model - no PSU or
blade hardware, no load-sharing performance claim.  Deterministic.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from droop import Params, load_profile, simulate, steady_state  # noqa: E402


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
    t, V, I = simulate(p, remove_psu=True)
    r_o = p.r_o_arr()

    print("PSU droop load-share 65 - main.py (averaged simulation; "
          "textbook droop model, no hardware)")
    print("Configuration")
    print(f"  N = {p.n} PSUs, V0 = {p.v0} V, droop m = {p.m*1e3:.1f} mV/A, "
          f"R_o = {list(r_o*1e3)} mOhm (spread), L = {p.l*1e6:.0f} uH, "
          f"C = {p.c*1e3:.0f} mF")
    print(f"  load: {p.i_load0:.0f} A -> {p.i_load1:.0f} A at t = "
          f"{p.step_at} s; PSU 0 unplugged at t = {p.remove_at} s; "
          f"t_end = {p.t_end} s, dt = {p.dt*1e6:.0f} us, RK4")
    print("  deterministic: no randomness")

    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 steady state
    rep.section("Steady state vs analytic solution (10 A, all PSUs)")
    mask0 = t < p.step_at - 0.2
    v_ss, i_ss = steady_state(p, p.i_load0)
    v_num = V[mask0][-1]
    i_num = I[mask0][-1]
    rep.check("A01", "bus voltage matches analytic steady state (< 0.1%)",
              abs(v_num - v_ss) / v_ss < 1e-3,
              f"sim {v_num:.6f} V vs analytic {v_ss:.6f} V")
    rep.metric("v_ss_V", v_ss)
    rep.check("A02", "all PSU currents match analytic (< 0.5% each)",
              np.all(np.abs(i_num - i_ss) / i_ss < 5e-3),
              "max rel err "
              f"{np.max(np.abs(i_num - i_ss) / i_ss) * 100:.3f}%")
    rep.check("S01", f"equal sharing despite R_o spread: max deviation "
              "from mean < 1%",
              np.max(np.abs(i_num - i_num.mean())) / i_num.mean() < 0.01,
              f"I = {np.round(i_num, 4)} A, spread "
              f"{np.max(np.abs(i_num - i_num.mean())) / i_num.mean() * 100:.3f}%")
    rep.metric("share_spread_pct", np.max(np.abs(i_num - i_num.mean()))
               / i_num.mean() * 100)

    # ============================================ 2 droop law
    rep.section("Droop law (per-PSU and bus)")
    resid = p.v0 - v_num - (p.m + r_o) * i_num
    rep.check("D01", "per-PSU droop law V0 - V = (m + R_o_i) I_i, residual "
              "< 1 mV",
              np.max(np.abs(resid)) < 1e-3,
              f"max |residual| = {np.max(np.abs(resid))*1e3:.4f} mV")
    v_pred = p.v0 - (p.m + r_o.mean()) * i_num.mean()
    rep.check("D02", "bus droop ~ (m + mean R_o) * mean(I): within 1%",
              abs(v_num - v_pred) < 0.01 * (p.m + r_o.mean()) * i_num.mean(),
              f"V = {v_num:.5f}, V0 - (m+Ro)*I_mean = {v_pred:.5f}")

    # ============================================ 3 step-load transient
    rep.section("Step-load transient 10 A -> 30 A at t = 2 s")
    v_post = p.v0 - p.m * (p.i_load1 / p.n) - 0  # approx final droop
    v_fin_ss, i_fin_ss = steady_state(p, p.i_load1)
    seg = (t >= p.step_at) & (t < p.remove_at)
    v_seg = V[seg]
    dip = v_fin_ss - v_seg.min() if False else (V[t < p.step_at][-1]
                                               - v_seg.min())
    dip = V[t < p.step_at][-1] - v_seg.min()
    rep.check("T01", f"bus dip on step within 1-8% of V0 "
              f"({0.01*p.v0:.3f}-{0.08*p.v0:.3f} V)",
              0.01 * p.v0 < dip < 0.08 * p.v0,
              f"dip = {dip:.4f} V ({dip/p.v0*100:.2f}% of V0)")
    rep.metric("dip_V", dip)
    tail = (t >= p.step_at + 0.05) & (t < p.remove_at)
    settle_err = np.max(np.abs(V[tail] - v_fin_ss)) / v_fin_ss
    rep.check("T02", "settles to analytic 30 A steady state within 0.5% "
              "after 50 ms",
              settle_err < 5e-3,
              f"max tail err {settle_err*100:.3f}% (V_fin = "
              f"{v_fin_ss:.5f} V)")
    # sustained oscillation: after 50 ms the bus must stay within 0.1%
    # of the final value (the initial LC ring is allowed to decay)
    settled = (t >= p.step_at + 0.05) & (t < p.remove_at)
    ring_err = np.max(np.abs(V[settled] - v_fin_ss)) / p.v0
    rep.check("T03", "no sustained oscillation: |V - V_fin| < 0.1% of V0 "
              "for all t >= step + 50 ms",
              ring_err < 1e-3,
              f"max settled err {ring_err*100:.4f}% of V0")
    rep.metric("settled_err_pct_V0", ring_err * 100)
    rep.check("C01", "conservation at 30 A steady state: sum I = I_load",
              abs(I[tail][-1].sum() - p.i_load1) / p.i_load1 < 1e-3,
              f"sum I = {I[tail][-1].sum():.4f} A vs load {p.i_load1:.0f} A")

    # ============================================ 4 hot unplug
    rep.section("Hot-unplug PSU 0 at t = 3 s (load stays 30 A)")
    post = t >= p.remove_at + 0.05
    i0_tail = I[post, 0]
    rep.check("R01", "unplugged PSU current collapses to 0",
              np.max(np.abs(i0_tail)) < 1e-6,
              f"max |I_0| after unplug = {np.max(np.abs(i0_tail)):.2e} A")
    act = I[post][:, 1:]
    spread = np.max(np.abs(act[-1] - act[-1].mean())) / act[-1].mean()
    rep.check("R02", "remaining 3 PSUs re-share equally (< 2% spread)",
              spread < 0.02,
              f"I_1..3 = {np.round(act[-1], 4)} A, spread "
              f"{spread*100:.3f}%")
    rep.metric("reshare_spread_pct", spread * 100)
    v_fin3, i_fin3 = steady_state(p, p.i_load1, n_active=3)
    rep.check("R03", "bus voltage after unplug matches 3-PSU analytic "
              "(< 0.5%)",
              abs(V[post][-1] - v_fin3) / v_fin3 < 5e-3,
              f"sim {V[post][-1]:.5f} V vs analytic {v_fin3:.5f} V")
    rep.check("C02", "conservation after unplug: sum I_active = I_load",
              abs(I[post][-1].sum() - p.i_load1) / p.i_load1 < 1e-3,
              f"sum I = {I[post][-1].sum():.4f} A")

    if make_plots:
        _make_figure(img_dir, t, V, I, p)

    ok = all(cid_ok for _cid, cid_ok in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, t, V, I, p):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
    for i in range(p.n):
        ax1.plot(t, I[:, i], lw=1.2, label=f"PSU {i}")
    ax1.axvline(p.step_at, color="k", ls=":", lw=1)
    ax1.axvline(p.remove_at, color="r", ls="--", lw=1)
    ax1.set_ylabel("output current (A)")
    ax1.set_title("Droop load sharing: step load + hot unplug (simulated)")
    ax1.legend(ncol=4)
    ax1.grid(alpha=0.3)
    ax2.plot(t, V, lw=1.2, color="tab:blue")
    ax2.axvline(p.step_at, color="k", ls=":", lw=1)
    ax2.axvline(p.remove_at, color="r", ls="--", lw=1)
    ax2.set_xlabel("time (s)")
    ax2.set_ylabel("bus voltage (V)")
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "droop_share.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, pp in _results if pp)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
