"""PMSM field-oriented control simulator 53 - validation script.

Time-domain RK4 simulation of a PMSM drive under closed-loop FOC:
Clarke/Park transforms, decoupled d/q PI current regulators with
clamping anti-windup, speed PI outer loop, SVPWM inverter (average
model, voltage-circle clamp).  One PASS/FAIL per check.

    python3 main.py

Disclosed textbook machine parameters on a simulated motor - no motor
hardware, no drive product claim.  Deterministic fixed-step RK4.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from foc import (Params, clarke, inverse_clarke, inverse_park, park,
                 pi_step, simulate, svpwm_duties, torque_em)  # noqa: E402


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

    print("PMSM FOC simulator 53 - main.py (Clarke/Park, dq PI anti-windup, "
          "SVPWM; simulated motor, no hardware)")
    print("Configuration")
    print(f"  Rs {p.rs} ohm, Ld=Lq {p.ld*1e3} mH, psi_f {p.psi_f} Wb, "
          f"p {p.p}, J {p.j} kg m^2, Vdc {p.vdc:.0f} V")
    print(f"  dt {p.dt*1e6:.0f} us, T {p.t_total} s; speed step 0 -> "
          f"{p.w_ref*60/(2*np.pi):.0f} rpm at t={p.t_ref} s; load "
          f"{p.t_load_mag} N m at t={p.t_load} s")
    print("  deterministic: fixed-step RK4, no randomness")

    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 transforms
    rep.section("Clarke / Park transforms")
    ia, ib, ic = 3.0, -1.2, -1.8
    va, vb = clarke(ia, ib, ic)
    a2, b2, c2 = inverse_clarke(va, vb)
    rep.check("T01", "Clarke->inverse Clarke round trip exact",
              max(abs(a2 - ia), abs(b2 - ib), abs(c2 - ic)) < 1e-12,
              f"err {max(abs(a2-ia), abs(b2-ib), abs(c2-ic)):.1e}")
    rep.check("T02", "balanced abc sums to zero through Clarke",
              abs(clarke(1.0, -0.5, -0.5)[0] - 1.0) < 1e-15
              and abs(clarke(1.0, -0.5, -0.5)[1]) < 1e-15,
              "alpha=1, beta=0")
    th = 0.7
    vd, vq = park(va, vb, th)
    va2, vb2 = inverse_park(vd, vq, th)
    rep.check("T03", "Park->inverse Park round trip exact",
              abs(va2 - va) < 1e-12 and abs(vb2 - vb) < 1e-12,
              f"err {max(abs(va2-va), abs(vb2-vb)):.1e}")
    tt = np.linspace(0, 0.01, 50)
    ang = 2 * np.pi * 100 * tt
    vd_arr = np.array([park(5 * np.cos(ang[i]), 5 * np.sin(ang[i]),
                            ang[i])[0] for i in range(50)])
    rep.check("T04", "rotating 100 Hz vector -> constant d (std < 1e-9)",
              abs(vd_arr.mean() - 5.0) < 1e-9 and vd_arr.std() < 1e-9,
              f"mean {vd_arr.mean():.6f}, std {vd_arr.std():.1e}")

    # ============================================ 1b integrator accuracy
    rep.section("RK4 integrator accuracy")
    from foc import rk4_step
    w0 = 50.0
    a_osc = np.array([[0.0, w0], [-w0, 0.0]])

    def osc(x):
        return a_osc @ x
    xr = np.array([1.0, 0.0])
    for _ in range(1000):
        xr = rk4_step(osc, xr, 1e-3)
    th_o = w0 * 1.0
    rep.check("I01", "RK4 on harmonic oscillator matches cos/sin to "
              "1e-5 after 1000 steps",
              abs(xr[0] - np.cos(th_o)) < 1e-5
              and abs(xr[1] + np.sin(th_o)) < 1e-5,
              f"x = [{xr[0]:.8f}, {xr[1]:.8f}] vs "
              f"[{np.cos(th_o):.8f}, {-np.sin(th_o):.8f}]")

    # ============================================ 2 SVPWM
    rep.section("SVPWM inverter")
    err = 0.0
    ok_range = True
    for th_e in np.linspace(0, 2 * np.pi, 37):
        for cd, cq in [(0, 100), (50, 80), (-120, 30), (200, -150)]:
            if np.hypot(cd, cq) > p.vdc / np.sqrt(3):
                continue
            da, db, dc = svpwm_duties(cd, cq, th_e, p.vdc)
            va_c, vb_c = inverse_park(cd, cq, th_e)
            va_r, vb_r = clarke((da - 0.5) * p.vdc, (db - 0.5) * p.vdc,
                                 (dc - 0.5) * p.vdc)
            err = max(err, abs(va_r - va_c), abs(vb_r - vb_c))
            ok_range &= min(da, db, dc) >= -1e-9 and max(da, db, dc) <= 1 + 1e-9
    rep.check("V01", "SVPWM volt-second equivalence: reconstructed alpha-"
              "beta = commanded (all angles/voltages)",
              err < 1e-9, f"max err {err:.2e} V")
    rep.check("V02", "all duties within [0, 1] over the sweep",
              ok_range, "min >= 0, max <= 1")
    # circle clamp in the loop is checked via applied voltage
    t, out, x = simulate(p)
    rep.check("V03", "applied v_dq equals commanded v_dq (unsaturated "
              "regime)",
              np.abs(out["v_q_applied"] - out["v_q"]).max() < 1e-6,
              f"max err {np.abs(out['v_q_applied']-out['v_q']).max():.2e} V")

    # ============================================ 3 anti-windup
    rep.section("PI anti-windup")
    xint = 0.0
    us = []
    for _ in range(10):
        u, xint = pi_step(1e6, xint, 1.0, 10.0, 0.01, -5.0, 5.0)
        us.append(u)
    rep.check("A01", "saturated PI clamps output and integrator does not "
              "wind up over 10 steps",
              all(u == 5.0 for u in us)
              and xint <= (5.0 - 1e6) / 10.0 + 1e6 * 0.01 + 1e-6,
              f"u all {us[0]}, xint after 10 steps {xint:.1f} (bounded)")
    u3, _ = pi_step(-1e6, 0.0, 1.0, 10.0, 0.01, -5.0, 5.0)
    rep.check("A02", "negative saturation clamps at u_min",
              u3 == -5.0, f"u {u3}")

    # ============================================ 4 closed loop
    rep.section("Closed-loop FOC run (speed step + load step)")
    w = out["w_m"]
    i_end = int(0.79 / p.dt)
    rep.check("S01", "speed tracks 1500 rpm at end within 1%",
              abs(w[-1] - p.w_ref) / p.w_ref < 0.01,
              f"w_end {w[-1]*60/(2*np.pi):.1f} rpm vs ref "
              f"{p.w_ref*60/(2*np.pi):.0f} rpm")
    rep.metric("w_end_rpm", w[-1] * 60 / (2 * np.pi))
    t90 = t[np.argmax(w >= 0.9 * p.w_ref)]
    rep.check("S02", "90% rise time in (0.05, 0.5) s",
              0.05 < t90 < 0.5, f"t90 = {t90:.3f} s")
    rep.metric("t90_s", t90)
    dip = w[int(p.t_load / p.dt):].min()
    rec = w[-1]
    rep.check("S03", "load step at 0.5 s: real dip (0.2-5%), recovers to "
              "ref by end",
              0.002 < (p.w_ref - dip) / p.w_ref < 0.05
              and abs(rec - p.w_ref) < 0.01 * p.w_ref,
              f"dip {dip*60/(2*np.pi):.0f} rpm, end {rec*60/(2*np.pi):.0f} rpm")
    i_q_ss_theory = (0.5 + p.b * p.w_ref) / (1.5 * p.p * p.psi_f)
    rep.check("C01", "steady i_q = (0.5 N m + B w) / (1.5 p psi_f)",
              abs(out["i_q"][i_end] - i_q_ss_theory) < 0.05,
              f"i_q {out['i_q'][i_end]:.3f} A vs theory {i_q_ss_theory:.3f} A")
    rep.metric("i_q_ss_a", out["i_q"][i_end])
    rep.check("C02", "i_d regulated to ~0 (|i_d| < 0.5 A at end)",
              abs(out["i_d"][-1]) < 0.5, f"i_d end {out['i_d'][-1]:.4f} A")
    tail = slice(int(0.6 / p.dt), None)
    rep.check("C03", "dq currents ~DC in steady state (ripple std < 0.5 A)",
              out["i_q"][tail].std() < 0.5,
              f"i_q std {out['i_q'][tail].std():.3f} A")
    te_chk = torque_em(p.p, p.psi_f, p.ld, p.lq, 0.0, 2.0)
    rep.check("E01", "torque = 1.5 p psi_f i_q at i_d=0",
              abs(te_chk - 1.5 * p.p * p.psi_f * 2.0) < 1e-12,
              f"Te(i_q=2) = {te_chk:.4f} N m")
    iq, idd, wm = out["i_q"][i_end], out["i_d"][i_end], out["w_m"][i_end]
    vq_res = out["v_q_applied"][i_end] - (p.rs * iq
               + p.p * wm * (p.ld * idd + p.psi_f))
    vd_res = out["v_d_applied"][i_end] - (p.rs * idd
               - p.p * wm * p.lq * iq)
    rep.check("E02", "steady-state voltage equations: v_q = Rs i_q + "
              "w_e(Ld i_d + psi_f), v_d = Rs i_d - w_e Lq i_q",
              abs(vq_res) < 0.5 and abs(vd_res) < 0.5,
              f"residuals v_q {vq_res:.3f} V, v_d {vd_res:.3f} V")
    rep.check("D01", "determinism: two runs identical",
              np.array_equal(simulate(p)[1]["w_m"], out["w_m"]),
              "bitwise equal")

    if make_plots:
        _make_figure(img_dir, p, t, out)

    ok = all(pp for _cid, pp in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, p, t, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))
    ax1.plot(t, out["w_m"] * 60 / (2 * np.pi), lw=1.2, label="w_m")
    ax1.plot(t, out["w_ref"] * 60 / (2 * np.pi), lw=1, ls="--",
             label="w_ref")
    ax1.set_xlabel("t (s)")
    ax1.set_ylabel("speed (rpm)")
    ax1.set_title("FOC speed loop (simulated PMSM)")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, out["i_q"], lw=1.2, label="i_q")
    ax2.plot(t, out["i_d"], lw=1.0, label="i_d")
    ax2.plot(t, out["i_q_ref"], lw=1, ls="--", label="i_q ref")
    ax2.set_xlabel("t (s)")
    ax2.set_ylabel("current (A)")
    ax2.set_title("dq currents")
    ax2.legend()
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "foc_response.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, pp in _results if pp)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
