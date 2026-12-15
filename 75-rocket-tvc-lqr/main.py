"""Rocket gimbal TVC state-space + LQR - validation script.

8-state pitch-channel plant (rigid body + slosh + flex + gimbal servo),
LQR via CARE with output-feedback tracking feedforward, deterministic
wind-shear gust.  Checks: plant structure, open/closed-loop stability,
CARE residual, tracking accuracy, disturbance rejection vs open loop,
actuator and modal limits.  One PASS/FAIL per check, METRIC lines,
figure into docs/img/.

    python3 main.py

Simulated textbook model - no launch vehicle, no flight data, no
control-performance claim for any real rocket.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tvc import (N_STATES, build_plant, care_residual, gust, lqr_gain,
                 simulate, tracking_feedforward)  # noqa: E402

REF = 0.05                 # pitch reference [rad]
DELTA_MAX = np.deg2rad(25)  # gimbal actuator limit [rad]

Q = np.diag([5000.0, 20.0, 5.0, 1.0, 5.0, 1.0, 1.0, 0.1])
R = np.array([[10.0]])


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
    print("Rocket gimbal TVC state-space + LQR 75 - main.py (simulated "
          "textbook plant; no vehicle, no flight data)")
    print("Configuration")
    p = build_plant()
    print(f"  states: th, thd, slosh, sloshd, flex, flexd, gimbal, "
          f"gimbald ({N_STATES})")
    print(f"  modes: rigid {p.wr} rad/s z={p.zr}, slosh {p.ws} rad/s "
          f"z={p.zs}, flex {p.wf} rad/s z={p.zf}, servo {p.wa} rad/s "
          f"z={p.za}")
    print(f"  LQR: Q diag, R=1; ref {REF} rad; wind-shear gust at t~2 s; "
          f"delta limit +/-{np.rad2deg(DELTA_MAX):.0f} deg")
    print("  deterministic: RK4 + CARE, no randomness")

    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 plant structure
    rep.section("Plant structure and open-loop modes")
    rep.check("G01", "A is 8x8, B/E 8x1, C 1x8",
              p.A.shape == (8, 8) and p.B.shape == (8, 1)
              and p.E.shape == (8, 1) and p.C.shape == (1, 8),
              f"A{p.A.shape} B{p.B.shape} E{p.E.shape} C{p.C.shape}")
    ev = np.linalg.eigvals(p.A)
    freqs = sorted(abs(ev.imag))
    ws_d = p.ws * np.sqrt(1 - p.zs ** 2)
    rep.check("P01", "8 open-loop eigenvalues; fastest mode = gimbal "
              "servo, one mode near the slosh frequency",
              len(ev) == 8
              and abs(freqs[-1] - p.wa * np.sqrt(1 - p.za ** 2))
              / (p.wa * np.sqrt(1 - p.za ** 2)) < 0.05
              and abs(freqs[-2] - freqs[-1]) < 1e-9
              and min(abs(f - ws_d) / ws_d for f in freqs) < 0.10,
              f"top freqs {freqs[-2]:.2f}, {freqs[-1]:.2f} rad/s "
              f"(servo damped {p.wa * np.sqrt(1 - p.za**2):.2f}); "
              f"closest to slosh {ws_d:.2f}: "
              f"{min(freqs, key=lambda f: abs(f - ws_d)):.2f}")
    rep.check("P02", "open-loop plant is (marginally) stable: all Re < 0",
              all(e.real < 0 for e in ev),
              f"max Re = {max(e.real for e in ev):.4f}")
    dc_gain = float((p.C @ np.linalg.solve(-p.A, p.B))[0, 0])
    rep.check("P03", "positive control authority: DC gain u->theta > 0",
              dc_gain > 0, f"C(-A)^-1 B = {dc_gain:.4f} rad per unit u")

    # ============================================ 2 LQR synthesis
    rep.section("LQR synthesis (CARE) and closed-loop stability")
    K, X = lqr_gain(p.A, p.B, Q, R)
    res = care_residual(p.A, p.B, Q, R, X)
    rep.check("L01", "CARE residual < 1e-6",
              res < 1e-6, f"max|A^T X + X A - X B R^-1 B^T X + Q| = {res:.2e}")
    Acl = p.A - p.B @ K
    ev_cl = np.linalg.eigvals(Acl)
    rep.check("L02", "all 8 closed-loop eigenvalues in the left half "
              "plane",
              len(ev_cl) == 8 and all(e.real < 0 for e in ev_cl),
              f"max Re = {max(e.real for e in ev_cl):.4f}")
    rep.metric("cl_max_real", max(e.real for e in ev_cl))
    N = tracking_feedforward(p.A, p.B, p.C, K)
    rep.metric("feedforward_N", N)

    # ============================================ 3 closed-loop sims
    rep.section("Closed-loop tracking and wind-shear rejection")
    t, x_cl = simulate(p, K, N, t_end=15.0, dt=2e-3, ref=REF,
                       with_wind=True)
    _t, x_ol = simulate(p, None, 0.0, t_end=15.0, dt=2e-3, ref=REF,
                       with_wind=True)
    th_cl, th_ol = x_cl[:, 0], x_ol[:, 0]
    dl_cl = x_cl[:, 6]
    tail = t >= 14.5
    rep.check("S01", "step tracking: |theta(15 s) - ref| < 2% of ref",
              abs(th_cl[-1] - REF) < 0.02 * REF,
              f"theta(15s) = {th_cl[-1]:.5f} rad vs ref {REF}")
    rep.metric("theta_ss_err_pct", abs(th_cl[-1] - REF) / REF * 100)
    mx_cl, mx_ol = np.max(np.abs(th_cl)), np.max(np.abs(th_ol))
    rep.check("S02", "wind shear: closed-loop max|theta| < 60% of "
              "open-loop, and settles (|theta-ref| < 0.01 rad in last 0.5 s)",
              mx_cl < 0.6 * mx_ol and mx_ol > 1e-6
              and np.max(np.abs(th_cl[tail] - REF)) < 0.01,
              f"max|th| CL {mx_cl:.4f} vs OL {mx_ol:.4f} rad "
              f"(ratio {mx_cl/mx_ol:.3f}), tail {np.max(np.abs(th_cl[tail] - REF)):.2e}")
    rep.metric("max_theta_cl", mx_cl)
    rep.metric("max_theta_ol", mx_ol)
    rep.check("S03", f"gimbal stays within +/-{np.rad2deg(DELTA_MAX):.0f} "
              "deg",
              np.max(np.abs(dl_cl)) <= DELTA_MAX,
              f"max|delta| = {np.rad2deg(np.max(np.abs(dl_cl))):.2f} deg")
    rep.metric("max_delta_deg", np.rad2deg(np.max(np.abs(dl_cl))))
    sl_cl, fl_cl = x_cl[:, 2], x_cl[:, 4]
    sl_ol, fl_ol = x_ol[:, 2], x_ol[:, 4]
    rep.check("S04", "slosh/flex modal coordinates stay bounded "
              "under closed loop (|sl| < 0.5, |fl| < 0.5)",
              np.max(np.abs(sl_cl)) < 0.5 and np.max(np.abs(fl_cl)) < 0.5,
              f"max|sl| {np.max(np.abs(sl_cl)):.3f}, "
              f"max|fl| {np.max(np.abs(fl_cl)):.4f}")
    rep.check("S05", "slosh mode is coupled to the rigid body: open-loop "
              "wind excites it (max|sl| > 0.01)",
              np.max(np.abs(sl_ol)) > 0.01,
              f"max|sl| open loop = {np.max(np.abs(sl_ol)):.4f}")

    if make_plots:
        _make_figure(img_dir, t, th_ol, th_cl, dl_cl)

    ok = all(p for _cid, p in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, t, th_ol, th_cl, dl_cl):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
    ax1.plot(t, th_ol, label="open loop", lw=1.5)
    ax1.plot(t, th_cl, label="LQR closed loop", lw=1.5)
    ax1.axhline(REF, color="gray", ls=":", lw=1, label="reference")
    ax1.set_ylabel("pitch angle (rad)")
    ax1.set_title("TVC pitch channel under wind-shear gust (t~2 s)")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, np.rad2deg(dl_cl), lw=1.5, color="tab:red")
    ax2.axhline(np.rad2deg(DELTA_MAX), color="k", ls="--", lw=1)
    ax2.axhline(-np.rad2deg(DELTA_MAX), color="k", ls="--", lw=1)
    ax2.set_xlabel("time (s)")
    ax2.set_ylabel("gimbal angle (deg)")
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "tvc_response.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
