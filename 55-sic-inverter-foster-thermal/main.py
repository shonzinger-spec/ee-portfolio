"""SiC traction inverter Foster thermal 55 - validation script.

Aggressive 0->120 km/h acceleration profile -> phase current -> per-switch
conduction loss (T-dependent Vce/Rds(on)) + switching loss (f_sw V I,
T-dependent) -> 4-stage Foster RC network solved exactly per step with a
matrix exponential.  One PASS/FAIL per check.

    python3 main.py

Disclosed textbook-style model on a simulated 800 V vehicle - no SiC
module datasheet, no vehicle, no thermal design claim.  Deterministic.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from thermal import (Params, acceleration_profile, foster_matrices, p_cond,
                     p_module, p_sw, phase_current, r_ds_on,
                     simulate_profile, step_response_exact, v_ce)  # noqa: E402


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
    s = simulate_profile(p)
    a, b = foster_matrices(p.r_foster, p.c_foster)

    print("SiC inverter Foster thermal 55 - main.py (4-stage Foster RC, "
          "acceleration profile; simulated 800 V vehicle, no hardware)")
    print("Configuration")
    print(f"  profile: 0 -> {p.v_max*3.6:.0f} km/h in {p.t_acc:.0f} s, "
          f"then hold, {p.t_total:.0f} s @ dt {p.dt*1e3:.0f} ms; "
          f"m = 1800 kg, Vdc = 800 V, f_sw = 10 kHz, m = 0.8")
    print(f"  Foster: R = {p.r_foster} K/W (sum {p.r_foster.sum():.3f}), "
          f"C = {p.c_foster} J/K, tau = {p.r_foster*p.c_foster} s")
    print(f"  loss model: Vce = 1.2(1+0.004 dT) + Rds(on)(1+0.005 dT) I, "
          f"P_sw = f_sw*0.5e-6*(1+0.006 dT)*Vdc*I_pk/pi")
    print("  deterministic: exact expm updates, no randomness")

    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 network structure
    rep.section("Foster network structure")
    n_st = a.shape[0]
    rep.check("G01", "A tridiagonal, interior rows sum to 0, last row "
              "sinks to ambient, all eigenvalues negative",
              np.allclose(np.abs(a[np.triu_indices(n_st, 2)]), 0)
              and np.allclose(np.abs(a[np.tril_indices(n_st, -2)]), 0)
              and np.allclose(a[1:-1].sum(axis=1), 0, atol=1e-9)
              and abs(a[-1].sum() + 1.0 / (p.r_foster[-1] * p.c_foster[-1]))
              < 1e-9
              and b[0] != 0 and np.all(b[1:] == 0)
              and np.linalg.eigvals(a).real.max() < 0,
              f"max real eig {np.linalg.eigvals(a).real.max():.2f} < 0")
    rep.check("G02", "DC gain = sum R (R_th) exactly",
              abs(-np.linalg.solve(a, b)[0] - p.r_foster.sum()) < 1e-12,
              f"-A^-1 B = {-np.linalg.solve(a, b)[0]:.4f} vs sum R "
              f"{p.r_foster.sum():.4f} K/W")

    # ============================================ 2 step response
    rep.section("Constant-power step response (exact expm)")
    ts, xs = step_response_exact(p, 200.0, t_end=60.0)
    rise = xs[:, 0]
    rep.check("S01", "monotone rise, saturates at Ta + P*sum(R)",
              np.all(np.diff(rise) >= -1e-12)
              and abs(rise[-1] - 200.0 * p.r_foster.sum()) < 1e-6,
              f"T_j(60s)-Ta = {rise[-1]:.4f} vs {200*p.r_foster.sum():.4f} K")
    p1 = Params(r_foster=np.array([0.03]), c_foster=np.array([20.0]))
    ts1, xs1 = step_response_exact(p1, 100.0, t_end=5.0)
    th = 100.0 * 0.03 * (1 - np.exp(-ts1 / 0.6))
    rep.check("S02", "single stage matches 1-exp(-t/RC) analytic exactly",
              np.abs(xs1[:, 0] - th).max() < 1e-9,
              f"max err {np.abs(xs1[:, 0] - th).max():.2e} K")

    # ============================================ 3 loss model
    rep.section("Loss model (T-dependent conduction + switching)")
    rep.check("C01", "Vce(T) increases with T and equals V0 + r(T) I at "
              "25 C",
              v_ce(150, 100) > v_ce(25, 100)
              and abs(v_ce(25, 100) - (1.2 + r_ds_on(25) * 100)) < 1e-12,
              f"Vce(25) {v_ce(25,100):.3f} V, Vce(150) {v_ce(150,100):.3f} V")
    rep.check("C02", "conduction loss grows with current and with T",
              p_cond(150, 200) > p_cond(25, 200) > p_cond(25, 100) > 0,
              f"{p_cond(25,100):.1f} < {p_cond(25,200):.1f} < "
              f"{p_cond(150,200):.1f} W")
    rep.check("C03", "Rds(on)(T) = r25 (1 + B_T dT) exactly, increasing",
              abs(r_ds_on(150) - 0.008 * (1 + 0.005 * 125)) < 1e-15
              and r_ds_on(150) > r_ds_on(25) == 0.008,
              f"Rds(25) {r_ds_on(25)*1e3:.1f} mOhm, Rds(150) "
              f"{r_ds_on(150)*1e3:.1f} mOhm")
    rep.check("W01", "switching loss = f_sw*E, grows with V, I, T",
              p_sw(150, 282.8) > p_sw(25, 282.8) > p_sw(25, 141.4) > 0
              and abs(p_sw(25, 141.4) / p_sw(25, 282.8) - 0.5) < 1e-12,
              f"{p_sw(25,141.4):.1f} / {p_sw(25,282.8):.1f} / "
              f"{p_sw(150,282.8):.1f} W")
    rep.check("W02", "switching tempco exact: P_sw(150)/P_sw(25) = "
              "1 + C_T*125",
              abs(p_sw(150, 282.8) / p_sw(25, 282.8)
                  - (1 + 0.006 * 125)) < 1e-12,
              f"ratio {p_sw(150,282.8)/p_sw(25,282.8):.4f} vs "
              f"{1+0.006*125:.4f}")

    # ============================================ 4 profile run
    rep.section("Acceleration profile run")
    t, v, f, p_mech = acceleration_profile(p)
    rep.check("P01", "speed ramps linearly to v_max at t_acc then holds",
              abs(v[int(p.t_acc / p.dt)] - p.v_max) < 1e-9
              and v[-1] == p.v_max and abs(v[0]) < 1e-12,
              f"v(t_acc) = {v[int(p.t_acc/p.dt)]*3.6:.1f} km/h")
    rep.check("P02", "phase current = P_mech / (1.5 Vdc m) and peaks at "
              "end of accel",
              abs(s["i_rms"][-1] - p_mech[-1] / (1.5 * 800 * 0.8)) < 1e-9
              and abs(int(np.argmax(s["i_rms"])) - int(p.t_acc / p.dt)) <= 1,
              f"I_pk = {s['i_rms'].max():.1f} A at t ~ t_acc")
    rep.check("T01", "T_j rises during accel, peaks at end of accel "
              "(80-110 C), cools at cruise",
              80 < s["t_j"].max() < 110
              and abs(int(np.argmax(s["t_j"])) - int(p.t_acc / p.dt)) <= 1
              and s["t_j"][-1] < s["t_j"].max(),
              f"T_j peak {s['t_j'].max():.1f} C, cruise {s['t_j'][-1]:.1f} C")
    rep.metric("t_j_peak_c", s["t_j"].max())
    rep.metric("p_loss_peak_w", s["p_loss"].max())
    rep.check("T02", "T_j stays below Ta + P_loss_max * sum(R) at all "
              "times (passivity bound)",
              np.all(s["t_j"] - p.t_amb <= s["p_loss"].max()
                     * p.r_foster.sum() + 1e-9),
              f"max rise {s['t_j'].max()-p.t_amb:.1f} K <= bound "
              f"{s['p_loss'].max()*p.r_foster.sum():.1f} K")

    if make_plots:
        _make_figure(img_dir, p, s, ts, xs)

    ok = all(pp for _cid, pp in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, p, s, ts, xs):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))
    ax1.plot(s["t"], s["v"] * 3.6, lw=1.5, label="speed")
    ax1b = ax1.twinx()
    ax1b.plot(s["t"], s["i_rms"], lw=1.2, color="tab:orange",
              label="phase current")
    ax1.set_xlabel("t (s)")
    ax1.set_ylabel("speed (km/h)")
    ax1b.set_ylabel("I_rms (A)", color="tab:orange")
    ax1.set_title("Acceleration profile (simulated 800 V vehicle)")
    ax1.grid(alpha=0.3)
    ax2.plot(s["t"], s["t_j"], lw=1.5, label="T_j profile run")
    ax2.plot(ts, p.t_amb + xs[:, 0], lw=1.2, ls="--",
             label="200 W step response")
    ax2.axhline(p.t_amb, color="k", ls=":", lw=1)
    ax2.set_xlabel("t (s)")
    ax2.set_ylabel("junction temp (C)")
    ax2.set_title("Foster-network T_j (4-stage, exact expm)")
    ax2.legend()
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "foster_tj.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, pp in _results if pp)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
