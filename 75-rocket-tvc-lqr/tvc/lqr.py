"""LQR synthesis via the continuous algebraic Riccati equation (CARE)
and output-feedback tracking feedforward.

    0 = A^T X + X A - X B R^-1 B^T X + Q      (scipy solve_continuous_are)
    K = R^-1 B^T X
    N = -1 / (C (A - B K)^-1 B)               (zero steady-state error)
"""

from __future__ import annotations

import numpy as np
from scipy.linalg import solve_continuous_are


def care_residual(A, B, Q, R, X) -> float:
    Rinv = np.linalg.inv(R)
    M = A.T @ X + X @ A - X @ B @ Rinv @ B.T @ X + Q
    return float(np.max(np.abs(M)))


def lqr_gain(A, B, Q, R):
    """Return (K, X)."""
    X = solve_continuous_are(A, B, Q, R)
    K = np.linalg.inv(R) @ B.T @ X
    return K, X


def tracking_feedforward(A, B, C, K) -> float:
    """N such that C x_ss = ref for a step reference (closed loop)."""
    Acl = A - B @ K
    return float(-1.0 / (C @ np.linalg.solve(Acl, B))[0, 0])
