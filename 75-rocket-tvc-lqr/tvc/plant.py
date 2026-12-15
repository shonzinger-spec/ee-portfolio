"""State-space plant for a launch-vehicle pitch channel with gimbaled
thrust vector control (TVC).

States x = [th, thd, sl, sld, fl, fld, dl, dld]:
  th   pitch angle [rad]            thd  pitch rate [rad/s]
  sl   slosh modal coordinate       sld  its rate
  fl   flex modal coordinate        fld  its rate
  dl   gimbal angle [rad]           dld  gimbal rate [rad/s]

Disclosed simulation model (textbook lumped modes, NOT a vehicle model):
  th_ddot = -wr^2 th - 2 zr wr thd + ks sl + kf fl + (T*lg/I) dl + d
  sl_ddot = -ws^2 sl - 2 zs ws sld - th_ddot          (slosh follows accel)
  fl_ddot = -wf^2 fl - 2 zf wf fld + cf th_ddot       (flex follows accel)
  dl_ddot = -wa^2 dl - 2 za wa dld + wa^2 u           (2nd-order servo)

with d the wind-shear disturbance moment (normalized), u the actuator
command.  All matrices are assembled explicitly in build_plant().
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

N_STATES = 8


@dataclass
class Plant:
    A: np.ndarray
    B: np.ndarray            # actuator command u
    E: np.ndarray            # wind-shear disturbance d
    C: np.ndarray            # measured output = pitch angle
    wr: float
    zr: float
    ws: float
    zs: float
    wf: float
    zf: float
    wa: float
    za: float
    ks: float
    kf: float
    cf: float
    t_lg_over_i: float


def build_plant() -> Plant:
    # rigid-body pitch: natural freq 0.8 rad/s, damping 0.05 (aero)
    wr, zr = 0.8, 0.05
    # fuel slosh mode: 2.5 rad/s, damping 0.03
    ws, zs = 2.5, 0.03
    # first flex mode: 6.0 rad/s, damping 0.02
    wf, zf = 6.0, 0.02
    # gimbal actuator: 30 rad/s bandwidth, damping 0.7
    wa, za = 30.0, 0.7
    # couplings and control authority (disclosed simulation constants)
    ks, kf, cf = 0.15, 0.10, 0.05
    t_lg_over_i = 2.0        # T*lg/I  [rad/s^2 per rad of gimbal]

    A = np.zeros((N_STATES, N_STATES))
    A[0, 1] = 1.0                                   # th_ddot = ... thd
    A[1, 0] = -wr * wr
    A[1, 1] = -2 * zr * wr
    A[1, 2] = ks
    A[1, 4] = kf
    A[1, 6] = t_lg_over_i
    A[2, 3] = 1.0                                   # sl_ddot = ... sld
    A[3, 2] = -ws * ws
    A[3, 3] = -2 * zs * ws
    for j in range(N_STATES):                       # - th_ddot coupling
        A[3, j] -= A[1, j]
    A[4, 5] = 1.0                                   # fl_ddot = ... fld
    A[5, 4] = -wf * wf
    A[5, 5] = -2 * zf * wf
    for j in range(N_STATES):                       # + cf * th_ddot
        A[5, j] += cf * A[1, j]
    A[6, 7] = 1.0                                   # dl_ddot = ... dld
    A[7, 6] = -wa * wa
    A[7, 7] = -2 * za * wa

    B = np.zeros((N_STATES, 1))
    B[7, 0] = wa * wa
    E = np.zeros((N_STATES, 1))
    E[1, 0] = 1.0                                   # wind shear moment
    C = np.zeros((1, N_STATES))
    C[0, 0] = 1.0                                   # measure pitch

    return Plant(A=A, B=B, E=E, C=C, wr=wr, zr=zr, ws=ws, zs=zs,
                 wf=wf, zf=zf, wa=wa, za=za, ks=ks, kf=kf, cf=cf,
                 t_lg_over_i=t_lg_over_i)


def gust(t: float) -> float:
    """Deterministic wind-shear gust profile [normalized moment]."""
    return 0.6 * math.sin(2 * math.pi * 0.5 * t) * \
        math.exp(-((t - 2.0) / 1.2) ** 2)


def simulate(p: Plant, K, N: float, t_end: float = 5.0, dt: float = 1e-3,
             ref: float = 0.05, with_wind: bool = True):
    """RK4 sim.  K None -> open loop: dx = A x + E gust(t).
    Closed loop: dx = A x + B (N*ref - K x) + E gust(t).
    Returns (t, x) arrays; deterministic.
    """
    n = int(round(t_end / dt))
    t = np.arange(n + 1) * dt
    x = np.zeros((n + 1, N_STATES))
    B = p.B.flatten()
    E = p.E.flatten()
    np.seterr(all="ignore")          # mutants may blow up; checks catch it
    for k in range(n):
        tk = t[k]

        def f(xx, tt):
            wind = E * gust(tt) if with_wind else 0.0
            if K is None:
                return p.A @ xx + wind
            u = N * ref - float((K @ xx)[0])
            return p.A @ xx + B * u + wind

        k1 = f(x[k], tk)
        k2 = f(x[k] + 0.5 * dt * k1, tk + 0.5 * dt)
        k3 = f(x[k] + 0.5 * dt * k2, tk + 0.5 * dt)
        k4 = f(x[k] + dt * k3, tk + dt)
        x[k + 1] = x[k] + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
    return t, x
