"""PMSM FOC model (disclosed textbook parameters).

Machine (surface PMSM, disclosed sim values):
  Rs = 0.5 ohm, Ld = Lq = 0.8 mH, psi_f = 0.05 Wb, p = 4 pole pairs,
  J = 0.002 kg m^2, B = 1e-4 N m s.
Electrical (dq, rotor frame), theta_e = p * theta_m:
  v_d = Rs i_d + Ld di_d/dt - w_e Lq i_q
  v_q = Rs i_q + Lq di_q/dt + w_e (Ld i_d + psi_f)
Mechanical:
  J dw_m/dt = Te - B w_m - T_L,  Te = 1.5 p (psi_f i_q + (Ld-Lq) i_d i_q)
Control (dt loop):
  speed PI (anti-windup) -> i_q*; i_d* = 0
  current PI x2 (anti-windup) -> v_d*, v_q*; clamp to Vdc/sqrt(3)
  SVPWM -> phase duties -> average phase voltages -> Clarke -> v_dq applied
State integrated with fixed-step RK4: [i_d, i_q, w_m, x_q (int), x_w (int)].
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Params:
    rs: float = 0.5
    ld: float = 0.8e-3
    lq: float = 0.8e-3
    psi_f: float = 0.05
    p: int = 4
    j: float = 0.002
    b: float = 1e-4
    vdc: float = 400.0
    dt: float = 2e-5
    t_total: float = 0.8
    w_ref: float = 1500.0 * 2 * np.pi / 60.0   # rad/s mechanical
    i_d_ref: float = 0.0                         # d-axis current ref
    t_ref: float = 0.2                           # speed step time
    t_load: float = 0.5
    t_load_mag: float = 0.5                      # N m
    kp_w: float = 0.3
    ki_w: float = 30.0
    kp_i: float = 0.8
    ki_i: float = 200.0
    i_max: float = 30.0
    v_max: float = 400.0 / np.sqrt(3.0)


# ---------------------------------------------------------------- transforms
def clarke(ia, ib, ic):
    """Amplitude-invariant Clarke: abc -> alpha beta."""
    va = (2.0 / 3.0) * (ia - 0.5 * ib - 0.5 * ic)
    vb = (2.0 / 3.0) * (np.sqrt(3.0) / 2.0) * (ib - ic)
    return va, vb


def inverse_clarke(va, vb):
    ia = va
    ib = -0.5 * va + (np.sqrt(3.0) / 2.0) * vb
    ic = -0.5 * va - (np.sqrt(3.0) / 2.0) * vb
    return ia, ib, ic


def park(va, vb, theta):
    vd = va * np.cos(theta) + vb * np.sin(theta)
    vq = -va * np.sin(theta) + vb * np.cos(theta)
    return vd, vq


def inverse_park(vd, vq, theta):
    va = vd * np.cos(theta) - vq * np.sin(theta)
    vb = vd * np.sin(theta) + vq * np.cos(theta)
    return va, vb


# ---------------------------------------------------------------- SVPWM
def svpwm_duties(vd, vq, theta_e, vdc):
    """Space vector PWM.  Returns phase duties (ta, tb, tc) in [0,1] for
    the commanded dq voltage at electrical angle theta_e.  Active vectors
    Vn=(sector) for T1 and Vn+1 for T2, zero vector for T0, with the
    min-max (common-mode) injection folded in by the t0/2 offsets."""
    va, vb = inverse_park(vd, vq, theta_e)
    v_ang = np.arctan2(vb, va) % (2 * np.pi)
    v_mag = np.hypot(va, vb)
    sector = min(int(v_ang // (np.pi / 3.0)) + 1, 6)  # 1..6
    phi = v_ang - (sector - 1) * np.pi / 3.0           # 0..60 deg in sector
    t1 = np.sqrt(3.0) * v_mag / vdc * np.sin(np.pi / 3.0 - phi)
    t2 = np.sqrt(3.0) * v_mag / vdc * np.sin(phi)
    t0 = 1.0 - t1 - t2
    if t0 < 0:                                          # overmodulation
        s = 1.0 / (t1 + t2)
        t1, t2, t0 = t1 * s, t2 * s, 0.0
    h = t0 / 2.0
    # V1=100 V2=110 V3=010 V4=011 V5=001 V6=101; sector n uses Vn (t1),
    # V(n+1) (t2); duty_x = t0/2 + sum of times phase x is high.
    table = {
        1: (h + t1 + t2, h + t2,       h),
        2: (h + t1,      h + t1 + t2,  h),
        3: (h,           h + t1 + t2,  h + t2),
        4: (h,           h + t1,       h + t1 + t2),
        5: (h + t2,      h,            h + t1 + t2),
        6: (h + t1 + t2, h,            h + t1),
    }
    return table[sector]


# ---------------------------------------------------------------- PI with anti-windup
def pi_step(e, x_int, kp, ki, dt, u_min, u_max):
    """Clamping anti-windup PI.  Returns (u, x_int_new)."""
    u = kp * e + ki * x_int
    if u > u_max:
        u = u_max
        x_new = (u_max - kp * e) / ki
    elif u < u_min:
        u = u_min
        x_new = (u_min - kp * e) / ki
    else:
        x_new = x_int + e * dt
    return u, x_new


# ---------------------------------------------------------------- dynamics
def torque_em(p, psi_f, ld, lq, i_d, i_q):
    return 1.5 * p * (psi_f * i_q + (ld - lq) * i_d * i_q)


def electrical_rhs(p: Params, i_d, i_q, w_m, v_d, v_q):
    w_e = p.p * w_m
    di_d = (v_d - p.rs * i_d + w_e * p.lq * i_q) / p.ld
    di_q = (v_q - p.rs * i_q - w_e * (p.ld * i_d + p.psi_f)) / p.lq
    return di_d, di_q


def mechanical_rhs(p: Params, i_d, i_q, w_m, t_load):
    te = torque_em(p.p, p.psi_f, p.ld, p.lq, i_d, i_q)
    return (te - p.b * w_m - t_load) / p.j


def rk4_step(f, x, dt, *args):
    k1 = f(x, *args)
    k2 = f(x + 0.5 * dt * k1, *args)
    k3 = f(x + 0.5 * dt * k2, *args)
    k4 = f(x + dt * k3, *args)
    return x + dt / 6.0 * (k1 + 2 * k2 + 2 * k3 + k4)


# ---------------------------------------------------------------- closed loop
def _plant_rhs(p, t_load):
    """Plant RHS for state [i_d, i_q, w_m, theta_m] with held v_d, v_q."""
    def f(x, v_d, v_q):
        i_d, i_q, w_m, theta_m = x
        di_d, di_q = electrical_rhs(p, i_d, i_q, w_m, v_d, v_q)
        dw = mechanical_rhs(p, i_d, i_q, w_m, t_load)
        return np.array([di_d, di_q, dw, w_m])
    return f


def simulate(p: Params):
    """Closed-loop FOC run.  Plant state x = [i_d, i_q, w_m, theta_m]
    integrated with fixed-step RK4 under ZOH control voltages; PI
    integrators updated once per step with clamping anti-windup."""
    n = int(round(p.t_total / p.dt)) + 1
    t = np.arange(n) * p.dt
    x = np.zeros(4)
    x_d_int = x_q_int = x_w_int = 0.0
    keys = ("i_d", "i_q", "w_m", "te", "v_d", "v_q", "i_q_ref", "w_ref",
            "duty_a", "duty_b", "duty_c", "v_d_applied", "v_q_applied")
    out = {k: np.zeros(n) for k in keys}
    plant = _plant_rhs(p, 0.0)
    for k in range(n):
        tk = t[k]
        w_ref = p.w_ref if tk >= p.t_ref else 0.0
        t_load = p.t_load_mag if tk >= p.t_load else 0.0
        plant = _plant_rhs(p, t_load)
        # outer speed loop -> i_q ref
        i_q_ref, x_w_int = pi_step(w_ref - x[2], x_w_int, p.kp_w, p.ki_w,
                                   p.dt, -p.i_max, p.i_max)
        # inner current loops (i_d* = 0), voltage circle clamp via pi limits
        v_d_star, x_d_int = pi_step(p.i_d_ref - x[0], x_d_int, p.kp_i,
                                    p.ki_i, p.dt, -p.v_max, p.v_max)
        v_q_star, x_q_int = pi_step(i_q_ref - x[1], x_q_int, p.kp_i,
                                    p.ki_i, p.dt, -p.v_max, p.v_max)
        v_mag = np.hypot(v_d_star, v_q_star)
        if v_mag > p.v_max:               # circle clamp
            v_d_star *= p.v_max / v_mag
            v_q_star *= p.v_max / v_mag
        theta_e = p.p * x[3]
        da, db, dc = svpwm_duties(v_d_star, v_q_star, theta_e, p.vdc)
        # average phase voltages (phase to DC-link midpoint)
        v_a = (da - 0.5) * p.vdc
        v_b = (db - 0.5) * p.vdc
        v_c = (dc - 0.5) * p.vdc
        va_al, vb_be = clarke(v_a, v_b, v_c)
        v_d_ap, v_q_ap = park(va_al, vb_be, theta_e)
        # log
        out["w_ref"][k] = w_ref
        out["i_q_ref"][k] = i_q_ref
        out["v_d"][k] = v_d_star
        out["v_q"][k] = v_q_star
        out["v_d_applied"][k] = v_d_ap
        out["v_q_applied"][k] = v_q_ap
        out["duty_a"][k], out["duty_b"][k], out["duty_c"][k] = da, db, dc
        out["i_d"][k], out["i_q"][k], out["w_m"][k] = x[0], x[1], x[2]
        out["te"][k] = torque_em(p.p, p.psi_f, p.ld, p.lq, x[0], x[1])
        # integrate plant one step with held voltages
        x = rk4_step(plant, x, p.dt, v_d_ap, v_q_ap)
    return t, out, x
