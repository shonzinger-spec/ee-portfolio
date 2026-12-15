"""Classic B-dot detumbling controller.

m = -k * B_dot / |B|^2   (all in the body frame)

B_dot is estimated from successive magnetometer samples (finite
difference).  The law dissipates rotational kinetic energy: the
magnetorquer dipole is driven anti-parallel to the field's rotation in
the body frame, so m x B opposes omega.  Rod moment is saturated at
M_MAX.  Deterministic.
"""

from __future__ import annotations

import numpy as np

M_MAX = 0.2          # magnetorquer rod max dipole [A m^2]


class BdotController:
    def __init__(self, k: float, fs: float = 10.0):
        self.k = k
        self.fs = fs
        self.dt = 1.0 / fs
        self.prev_b = None
        self.b_dot = np.zeros(3)

    def reset(self):
        self.prev_b = None
        self.b_dot = np.zeros(3)

    def update(self, b_body: np.ndarray) -> np.ndarray:
        """Magnetometer sample -> commanded dipole m_body [A m^2]."""
        if self.prev_b is None:
            self.b_dot = np.zeros(3)
        else:
            self.b_dot = (b_body - self.prev_b) / self.dt
        self.prev_b = b_body.copy()
        b2 = float(np.dot(b_body, b_body))
        if b2 <= 0:
            return np.zeros(3)
        m = -self.k * self.b_dot / b2
        n = np.linalg.norm(m)
        if n > M_MAX:
            m = m * (M_MAX / n)
        return m
