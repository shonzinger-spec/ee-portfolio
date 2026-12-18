"""Active cell balancing model (disclosed constants).

Pack: N = 100 series cells, each C_cell Ah (voltage ~ capacity since
1 Ah at 1 V; we track cell voltage directly with C_cell in Ah and
charge in Ah, V = Q/C).
Initial mismatch: seeded normal spread sigma_v around v0 (manufacturing
capacity mismatch), clipped to [v_min0, v_max0].
Active balancing (matrix switch, one transfer per iteration):
  i = argmax V, j = argmin V
  dq = alpha * C_cell * (V_i - V_j)          (charge moved out of hi)
  V_i -= dq / C_cell
  V_j += eta * dq / C_cell                   (eta = transfer efficiency)
Passive balancing (bleed resistor on hi cell only):
  V_i -= alpha * dq... i.e. dq_passive = beta * C_cell * (V_i - v0)
  V_i -= dq_passive / C_cell                 (energy dissipated)
Energy: E = 0.5 * C_cell * sum(V^2)  (per-unit, C_cell in Ah, V in V).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Params:
    n_cells: int = 100
    c_cell: float = 50.0          # Ah per cell
    v0: float = 3.7               # nominal cell voltage [V]
    sigma_v: float = 0.05         # initial manufacturing spread [V]
    seed: int = 42
    alpha: float = 0.02           # fraction of delta moved per iteration
    eta: float = 0.90             # active transfer efficiency
    beta: float = 0.02            # passive bleed fraction per iteration
    v_clip_lo: float = 3.3
    v_clip_hi: float = 4.1
    max_iter: int = 20000
    target_spread: float = 0.005  # 5 mV


def initial_voltages(p: Params) -> np.ndarray:
    rng = np.random.default_rng(p.seed)
    v = p.v0 + rng.normal(0.0, p.sigma_v, p.n_cells)
    return np.clip(v, p.v_clip_lo, p.v_clip_hi)


def step_active(v: np.ndarray, p: Params) -> tuple:
    """One matrix-switch iteration: move charge hi -> lo.
    Returns (v_new, i, j, dq)."""
    v = v.copy()
    i = int(np.argmax(v))
    j = int(np.argmin(v))
    dq = p.alpha * p.c_cell * (v[i] - v[j])
    v[i] -= dq / p.c_cell
    v[j] += p.eta * dq / p.c_cell
    return v, i, j, dq


def step_passive(v: np.ndarray, p: Params) -> tuple:
    """One bleed iteration: dissipate the hi cell toward v0."""
    v = v.copy()
    i = int(np.argmax(v))
    dq = p.beta * p.c_cell * max(v[i] - p.v0, 0.0)
    v[i] -= dq / p.c_cell
    return v, i, dq


def pack_energy(v: np.ndarray, p: Params) -> float:
    return 0.5 * p.c_cell * float(np.sum(v ** 2))


def run_active(p: Params, record=False):
    v = initial_voltages(p)
    energies = [pack_energy(v, p)] if record else None
    spreads = [float(v.max() - v.min())] if record else None
    for k in range(p.max_iter):
        v, _i, _j, _dq = step_active(v, p)
        if record:
            energies.append(pack_energy(v, p))
            spreads.append(float(v.max() - v.min()))
        if v.max() - v.min() <= p.target_spread:
            return v, k + 1, energies, spreads
    return v, p.max_iter, energies, spreads


def run_passive(p: Params):
    v = initial_voltages(p)
    for k in range(p.max_iter):
        v, _i, _dq = step_passive(v, p)
        if v.max() - v.min() <= p.target_spread:
            return v, k + 1
    return v, p.max_iter


def iterations_to(spreads, target: float) -> int:
    for k, s in enumerate(spreads):
        if s <= target:
            return k
    return len(spreads) - 1
