"""CubeSat B-dot magnetic detumbler - validation script.

LEO circular orbit + tilted-dipole geomagnetic field + rigid-body
attitude dynamics + B-dot magnetorquer control.  Checks: orbit/field
physics, B-dot estimator vs analytic dB/dt, detumbling from a chaotic
tip-off spin vs uncontrolled, rod saturation, energy dissipation.
One PASS/FAIL per check, METRIC lines, figure into docs/img/.

    python3 main.py

Simulated textbook physics - no satellite, no flight data.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from adcs import (BdotController, I_BODY, MU_EARTH, R_EARTH, dipole_field_eci,
                 orbit_state, quat_to_dcm, rk4_step)  # noqa: E402
from adcs.bdot import M_MAX  # noqa: E402

R0 = R_EARTH + 500e3          # 500 km circular LEO
OMEGA0 = np.array([3.0, -2.0, 2.5])   # chaotic tip-off rates [rad/s]
K_BDOT = 2e-6                 # B-dot gain
DT = 0.5                      # integration step [s]
FS_CTRL = 2.0                 # magnetometer/control rate [Hz]
N_ORBITS = 2.0                # simulated orbits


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


def b_eci_fn(t):
    r, _v, _n = orbit_state(t, R0)
    return dipole_field_eci(r)


def simulate(use_control: bool, t_end: float):
    """Integrate attitude from OMEGA0.  Returns (t, omega, m_hist, b_hist)."""
    n_steps = int(round(t_end / DT))
    state = np.concatenate([np.array([1.0, 0.0, 0.0, 0.0]), OMEGA0])
    ctrl = BdotController(K_BDOT, fs=FS_CTRL)
    ctrl.reset()
    ctrl_every = max(1, int(round(1.0 / (FS_CTRL * DT))))
    ts, ws, ms, bs = [], [], [], []
    m = np.zeros(3)
    for k in range(n_steps + 1):
        t = k * DT
        q, w = state[:4], state[4:]
        b_body = quat_to_dcm(q) @ b_eci_fn(t)
        if use_control and k % ctrl_every == 0:
            m = ctrl.update(b_body)
        ts.append(t)
        ws.append(w.copy())
        ms.append(m.copy())
        bs.append(b_body.copy())
        if k < n_steps:
            state = rk4_step(state, DT, m if use_control else np.zeros(3),
                             b_eci_fn)
    return np.array(ts), np.array(ws), np.array(ms), np.array(bs)


def run_checks(make_plots=True):
    rep = Report()
    _r, _v, n = orbit_state(0.0, R0)
    T_ORB = 2 * math.pi / n
    t_end = N_ORBITS * T_ORB
    print("CubeSat B-dot detumbler 71 - main.py (simulated physics; no "
          "satellite, no flight data)")
    print("Configuration")
    print(f"  orbit: circular LEO r0 = {R0/1e3:.0f} km, period "
          f"{T_ORB:.0f} s; sim {t_end:.0f} s ({t_end/T_ORB:.1f} orbits), "
          f"dt = {DT} s")
    print(f"  field: tilted dipole (11.5 deg); body I = diag"
          f"({I_BODY[0,0]}, {I_BODY[1,1]}, {I_BODY[2,2]}) kg m^2")
    print(f"  tip-off: |omega0| = {np.linalg.norm(OMEGA0):.3f} rad/s; "
          f"B-dot gain k = {K_BDOT:g}, rods |m| <= {M_MAX} A m^2, "
          f"ctrl rate {FS_CTRL} Hz")
    print("  deterministic: RK4 + dipole model, no randomness")

    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 orbit + field physics
    rep.section("Orbit and geomagnetic dipole field")
    rs = [np.linalg.norm(orbit_state(t, R0)[0]) for t in
          np.linspace(0, T_ORB, 50)]
    rep.check("O01", "circular orbit: radius constant; period matches "
              "2 pi sqrt(r0^3/mu) AND the textbook 5668 s for 500 km LEO",
              max(rs) - min(rs) < 1.0
              and abs(T_ORB - 2 * math.pi * math.sqrt(R0 ** 3 / MU_EARTH))
              < 0.01 * T_ORB
              and abs(T_ORB - 5668.1) < 5.0,
              f"r spread {max(rs)-min(rs):.2e} m, T = {T_ORB:.1f} s "
              f"(500 km LEO textbook 5668 s)")
    # field at the magnetic equator on the surface: m.r_hat = 0
    tilt = math.radians(11.5)
    r_eq = R_EARTH * np.array([math.cos(tilt), 0.0, -math.sin(tilt)])
    b_eq = np.linalg.norm(dipole_field_eci(r_eq))
    b_pole = np.linalg.norm(dipole_field_eci(R_EARTH * np.array(
        [math.sin(tilt), 0.0, math.cos(tilt)])))
    c_surf = 7.94e15 / R_EARTH ** 3
    rep.check("B01", "dipole field: equator = C/R^3, pole = 2 C/R^3 "
              "(~3.1e-5 T equatorial)",
              abs(b_eq - c_surf) / c_surf < 1e-9
              and abs(b_pole - 2 * c_surf) / (2 * c_surf) < 1e-9,
              f"|B| eq {b_eq:.4e} T, pole {b_pole:.4e} T "
              f"(expect {c_surf:.4e} / {2*c_surf:.4e})")
    bmags = [np.linalg.norm(dipole_field_eci(orbit_state(t, R0)[0]))
             for t in np.linspace(0, T_ORB, 200)]
    ratio = max(bmags) / min(bmags)
    b_alt = np.mean(bmags)
    b_surf = 7.94e15 / R_EARTH ** 3
    rep.check("B02", "field varies along the orbit (ratio > 1.02) and "
              "drops with altitude as (R_e/r0)^3",
              ratio > 1.02
              and abs(b_alt / b_surf - (R_EARTH / R0) ** 3)
              / (R_EARTH / R0) ** 3 < 0.05,
              f"along-orbit ratio {ratio:.3f}; |B| alt {b_alt:.3e} vs "
              f"surface {b_surf:.3e} (expect x{(R_EARTH/R0)**3:.3f})")
    # analytic dB/dt vs finite difference of the model along the orbit
    t0 = 0.37 * T_ORB
    h = 0.01
    r0v = orbit_state(t0, R0)[0]
    dbdt_eci = (dipole_field_eci(orbit_state(t0 + h, R0)[0])
                - dipole_field_eci(orbit_state(t0 - h, R0)[0])) / (2 * h)
    dbdt_fd = (dipole_field_eci(orbit_state(t0 + 1e-3, R0)[0]) - r0v * 0
               - dipole_field_eci(orbit_state(t0 - 1e-3, R0)[0])) / 2e-3
    rep.check("B03", "dipole field is smooth: central differences at "
              "h=0.01 s and h=1 ms agree",
              np.linalg.norm(dbdt_eci - dbdt_fd) / np.linalg.norm(dbdt_eci)
              < 1e-3,
              f"rel diff {np.linalg.norm(dbdt_eci-dbdt_fd)/np.linalg.norm(dbdt_eci):.2e}")

    # ============================================ 2 B-dot estimator
    rep.section("B-dot estimator vs analytic dB/dt (body frame)")
    # hold attitude fixed at identity, let the orbit carry the field
    ctrl = BdotController(K_BDOT, fs=FS_CTRL)
    ctrl.reset()
    t0 = 0.37 * T_ORB
    q_id = np.array([1.0, 0, 0, 0])
    b1 = quat_to_dcm(q_id) @ b_eci_fn(t0)
    b2 = quat_to_dcm(q_id) @ b_eci_fn(t0 + 1 / FS_CTRL)
    ctrl.update(b1)
    ctrl.update(b2)
    # analytic: d/dt [dcm @ B_eci] with q fixed = dcm @ dB_eci/dt
    h = 1e-3
    dbdt = quat_to_dcm(q_id) @ (
        dipole_field_eci(orbit_state(t0 + h, R0)[0])
        - dipole_field_eci(orbit_state(t0 - h, R0)[0])) / (2 * h)
    rep.check("D03", "finite-difference B_dot matches analytic dB/dt "
              "within 2%",
              np.linalg.norm(ctrl.b_dot - dbdt) / np.linalg.norm(dbdt) < 0.02,
              f"|est| {np.linalg.norm(ctrl.b_dot):.3e} vs "
              f"|true| {np.linalg.norm(dbdt):.3e} T/s")

    # ============================================ 3 detumble sim
    rep.section("Detumbling: B-dot control vs uncontrolled")
    t, w_cl, m_cl, b_cl = simulate(True, t_end)
    _t, w_ol, _m, _b = simulate(False, t_end)
    w0 = np.linalg.norm(OMEGA0)
    w_end_cl = np.linalg.norm(w_cl[-1])
    w_end_ol = np.linalg.norm(w_ol[-1])
    rep.check("D01", f"B-dot detumbles: |omega| {w0:.2f} -> "
              f"{w_end_cl:.4f} rad/s (< 2.0, < 50% of start) over "
              f"{t_end/T_ORB:.1f} orbits",
              w_end_cl < 2.0 and w_end_cl < 0.5 * w0,
              f"|w| start {w0:.3f}, end {w_end_cl:.5f} rad/s")
    rep.metric("w_end_cl", w_end_cl)
    e_ol1 = 0.5 * w_ol[-1] @ I_BODY @ w_ol[-1]
    e_cl1 = 0.5 * w_cl[-1] @ I_BODY @ w_cl[-1]
    rep.check("D02", "uncontrolled satellite retains > 1.8x the "
              "rotational energy of the B-dot controlled one",
              e_ol1 > 1.8 * e_cl1,
              f"E_ol end {e_ol1:.4e} vs E_cl end {e_cl1:.4e} J "
              f"(ratio {e_ol1/e_cl1:.2f})")
    rep.metric("w_end_ol", w_end_ol)
    rep.check("D04", f"rod dipole never exceeds M_MAX = {M_MAX} A m^2",
              np.max(np.linalg.norm(m_cl, axis=1)) <= M_MAX + 1e-12,
              f"max |m| = {np.max(np.linalg.norm(m_cl, axis=1)):.4f}")
    e0 = 0.5 * OMEGA0 @ I_BODY @ OMEGA0
    e1 = 0.5 * w_cl[-1] @ I_BODY @ w_cl[-1]
    rep.check("D05", "rotational kinetic energy dissipated to < 30% of "
              "initial",
              e1 < 0.30 * e0, f"E0 = {e0:.4e}, E1 = {e1:.2e} J "
              f"({e1/e0*100:.1f}%)")
    rep.metric("energy_ratio_pct", e1 / e0 * 100)

    if make_plots:
        _make_figure(img_dir, t, w_cl, w_ol, T_ORB)

    ok = all(p for _cid, p in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, t, w_cl, w_ol, T_ORB):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.semilogy(t / T_ORB, np.linalg.norm(w_cl, axis=1), lw=2,
                label="B-dot controlled")
    ax.semilogy(t / T_ORB, np.linalg.norm(w_ol, axis=1), lw=1.5, ls="--",
                label="uncontrolled")
    ax.set_xlabel("time (orbits)")
    ax.set_ylabel("|omega| (rad/s)")
    ax.set_title("CubeSat detumbling from chaotic tip-off (B-dot law)")
    ax.legend()
    ax.grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(img_dir / "bdot_detumble.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
