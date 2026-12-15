"""Birth-death CTMC of M = N+2 parallel UPS modules, N needed."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .empirical import EMPIRICAL


@dataclass
class Params:
    n_needed: int = 4          # N
    extra: int = 2             # +2
    mtbf_h: float = EMPIRICAL["ups_module"]["mtbf_h"]
    mttr_h: float = EMPIRICAL["ups_module"]["mttr_h"]
    mean_outage_h: float = 0.5     # mean utility blackout duration [h]
    battery_h: float = 0.25        # battery autonomy [h]

    @property
    def m(self) -> int:
        return self.n_needed + self.extra

    @property
    def lam(self) -> float:
        return 1.0 / self.mtbf_h

    @property
    def mu(self) -> float:
        return 1.0 / self.mttr_h

    @property
    def fail_from(self) -> int:
        """First failed-count state where the system is down (k >= 3)."""
        return self.m - self.n_needed + 1


def build_Q(p: Params) -> np.ndarray:
    """Generator matrix, states 0..M.  q[k,k+1] = (M-k)*lam, q[k,k-1] = mu."""
    M = p.m
    q = np.zeros((M + 1, M + 1))
    for k in range(M + 1):
        if k < M:
            q[k, k + 1] = (M - k) * p.lam
        if k > 0:
            q[k, k - 1] = p.mu
        q[k, k] = -(q[k].sum())
    return q


def steady_state(q: np.ndarray) -> np.ndarray:
    """Solve pi Q = 0, sum pi = 1 (replace one row with normalization)."""
    n = q.shape[0]
    a = q.T.copy()
    a[-1, :] = 1.0
    b = np.zeros(n)
    b[-1] = 1.0
    return np.linalg.solve(a, b)


def p_down(p: Params) -> tuple:
    """Exact steady-state probability of system failure + pi vector."""
    q = build_Q(p)
    pi = steady_state(q)
    return float(pi[p.fail_from:].sum()), pi


def closed_form_p_down(p: Params) -> float:
    """Product-form steady state of the birth-death chain."""
    M = p.m
    rho = p.lam / p.mu
    w = np.ones(M + 1)
    for k in range(1, M + 1):
        w[k] = w[k - 1] * (M - k + 1) * rho
    pi = w / w.sum()
    return float(pi[p.fail_from:].sum())


def single_module_unavailability(p: Params) -> float:
    return p.lam / (p.lam + p.mu)


def blackout_exceed_prob(p: Params) -> float:
    """P(utility blackout lasts longer than battery autonomy), outages
    exponentially distributed with mean mean_outage_h."""
    return math.exp(-p.battery_h / p.mean_outage_h)
