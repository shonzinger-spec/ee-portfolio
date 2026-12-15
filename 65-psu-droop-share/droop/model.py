"""Averaged droop model of N parallel PSUs on a shared bus."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Params:
    n: int = 4                 # number of parallel PSUs
    v0: float = 12.0           # nominal reference [V]
    m: float = 10e-3           # droop slope [V/A]
    r_o: tuple = (2.00e-3, 2.02e-3, 1.98e-3, 2.01e-3)  # output R spread [ohm]
    l: float = 10e-6           # output inductor [H]
    c: float = 2e-3            # bus capacitance [F]
    i_load0: float = 10.0      # initial load [A]
    step_at: float = 2.0       # step-load time [s]
    i_load1: float = 30.0      # load after step [A]
    remove_at: float = 3.0     # PSU 0 hot-unplugged at this time [s]
    t_end: float = 4.0
    dt: float = 2e-5

    def r_o_arr(self) -> np.ndarray:
        r = np.asarray(self.r_o[: self.n], dtype=float)
        if len(r) < self.n:
            r = np.resize(r, self.n)
        return r


def load_profile(p: Params, t: np.ndarray) -> np.ndarray:
    """Step-load current [A]: i_load0 -> i_load1 at step_at."""
    return np.where(t < p.step_at, p.i_load0, p.i_load1)


def simulate(p: Params, remove_psu: bool = True):
    """RK4 integration of the averaged model.

    State y = [V_bus, I_0..I_{n-1}].  If remove_psu, PSU 0 is
    disconnected at remove_at (its current is forced to 0 and it stops
    feeding the bus).  Returns (t, V, I) with I shape (n_t, n).
    """
    r_o = p.r_o_arr()
    n_steps = int(round(p.t_end / p.dt))
    t = np.arange(n_steps + 1) * p.dt
    il = load_profile(p, t)
    V = np.zeros(n_steps + 1)
    I = np.zeros((n_steps + 1, p.n))
    ystate = np.concatenate([[p.v0], np.full(p.n, p.i_load0 / p.n)])

    def f(s, i_load, active):
        v = s[0]
        cur = s[1:]
        v_cmd = p.v0 - p.m * cur
        di = (v_cmd - r_o * cur - v) / p.l
        dv = (np.sum(cur * active) - i_load) / p.c
        return np.concatenate([[dv], di])

    for k in range(n_steps):
        active = np.ones(p.n)
        if remove_psu and t[k] >= p.remove_at:
            active[0] = 0.0
        s = ystate
        k1 = f(s, il[k], active)
        k2 = f(s + 0.5 * p.dt * k1, il[k], active)
        k3 = f(s + 0.5 * p.dt * k2, il[k], active)
        k4 = f(s + p.dt * k3, il[k], active)
        ystate = s + p.dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
        if remove_psu and t[k + 1] >= p.remove_at:
            ystate[1] = 0.0          # PSU 0 unplugged: current collapses
        V[k + 1] = ystate[0]
        I[k + 1] = ystate[1:]
    V[0] = ystate[0]
    I[0] = ystate[1:]
    return t, V, I


def steady_state(p: Params, i_load: float, n_active: int | None = None):
    """Analytic steady state: V = V0 - (m + R_o_i) I_i, sum I_i = i_load.

    Solves the linear system for the n_active converters (default all).
    Returns (V_bus, I array of length n with zeros for inactive).
    """
    n = p.n if n_active is None else n_active
    r_o = p.r_o_arr()[:n]
    a = p.m + r_o
    # V = V0 - a_i I_i  and  sum I_i = i_load  ->  I_i = (V0 - V)/a_i
    # sum (V0 - V)/a_i = i_load  ->  V = (V0*sum(1/a_i) - i_load) / sum(1/a_i)
    inv = 1.0 / a
    v = (p.v0 * np.sum(inv) - i_load) / np.sum(inv)
    cur = (p.v0 - v) * inv
    full = np.zeros(p.n)
    full[:n] = cur
    return v, full
