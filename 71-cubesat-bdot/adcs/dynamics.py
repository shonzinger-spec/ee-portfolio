"""Rigid-body attitude dynamics with magnetorquer torque.

State: quaternion q (ECI->body) and body rate omega.
  q_dot = 0.5 * q (x) [omega, 0]
  I omega_dot = -omega x (I omega) + m_body x B_body
Magnetorquer dipole m_body [A m^2] produces torque m x B in the body
frame.  RK4 integration, deterministic.
"""

from __future__ import annotations

import numpy as np

I_BODY = np.diag([0.01, 0.012, 0.02])   # 3U CubeSat-class inertia [kg m^2]


def quat_normalize(q: np.ndarray) -> np.ndarray:
    return q / np.linalg.norm(q)


def quat_mul(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    w1, x1, y1, z1 = a
    w2, x2, y2, z2 = b
    return np.array([
        w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
        w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
        w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
        w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2])


def quat_to_dcm(q: np.ndarray) -> np.ndarray:
    """Direction cosine matrix mapping ECI vectors to the body frame
    for q evolving as q_dot = 0.5 q (x) [omega, 0] with body rates."""
    w, x, y, z = quat_normalize(q)
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)],
        [2 * (x * y - w * z), 1 - 2 * (x * x + z * z), 2 * (y * z + w * x)],
        [2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)]])


def torque(omega: np.ndarray, m_body: np.ndarray,
           b_body: np.ndarray) -> np.ndarray:
    return -np.cross(omega, I_BODY @ omega) + np.cross(m_body, b_body)


def rk4_step(state: np.ndarray, dt: float, m_body: np.ndarray,
             b_eci_fn) -> np.ndarray:
    """One RK4 step of [q(4), omega(3)].  b_eci_fn(t) -> B in ECI."""
    def f(s, t):
        q, w = s[:4], s[4:]
        qd = 0.5 * quat_mul(q, np.array([0.0, *w]))
        b_body = quat_to_dcm(q) @ b_eci_fn(t)
        wd = np.linalg.solve(I_BODY, torque(w, m_body, b_body))
        return np.concatenate([qd, wd])

    k1 = f(state, 0.0)
    k2 = f(state + 0.5 * dt * k1, 0.5 * dt)
    k3 = f(state + 0.5 * dt * k2, 0.5 * dt)
    k4 = f(state + dt * k3, dt)
    out = state + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
    out[:4] = quat_normalize(out[:4])
    return out
