from __future__ import annotations

from dataclasses import dataclass, fields
import math

import numpy as np
from scipy.integrate import solve_ivp

MODES = ("hold", "read", "write")
DEVICES = ("pull-down A", "pull-up A", "access A", "pull-down B", "pull-up B", "access B")


@dataclass(frozen=True)
class Cell:
    vdd_v: float = 0.8
    vtn_v: float = 0.25
    vtp_abs_v: float = 0.25
    beta_n: float = 180e-6
    beta_p: float = 110e-6
    beta_access: float = 130e-6
    node_cap_f: float = 1.5e-15

    def validate(self) -> None:
        for item in fields(self):
            value = getattr(self, item.name)
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{item.name} must be finite and positive")
        if self.vtn_v + self.vtp_abs_v >= self.vdd_v:
            raise ValueError("supply must exceed both thresholds together: below that, every transistor can be off "
                             "at once, and this model has no current for that")


def drain_current(gate, drain, source, beta, threshold):
    """Square-law NMOS current from drain to source, for drain at or above source. Works on arrays."""
    over = np.maximum(gate - source - threshold, 0.0)
    across = np.minimum(np.maximum(drain - source, 0.0), over)
    return beta * (over * across - 0.5 * across**2)


def node_current(cell: Cell, gate, node, bitline, wordline, shift=(0.0, 0.0, 0.0)):
    """Current that charges a storage node: pull-up, less pull-down, plus the access transistor."""
    low, high = np.minimum(node, bitline), np.maximum(node, bitline)
    access = drain_current(wordline, high, low, cell.beta_access, cell.vtn_v + shift[2])
    return (drain_current(cell.vdd_v - gate, cell.vdd_v - node, 0.0, cell.beta_p, cell.vtp_abs_v + shift[1])
            - drain_current(gate, node, 0.0, cell.beta_n, cell.vtn_v + shift[0])
            + np.where(bitline >= node, access, -access))


def bias(cell: Cell, mode: str) -> tuple[float, float, float]:
    """Word line, bit line at node Q and bit line at the other node. Writing puts a 0 into Q."""
    if mode not in MODES:
        raise ValueError("mode must be hold, read or write")
    v = cell.vdd_v
    return {"hold": (0.0, 0.0, 0.0), "read": (v, v, v), "write": (v, 0.0, v)}[mode]


def transfer_curve(cell: Cell, inputs, wordline: float, bitline, shift=(0.0, 0.0, 0.0)) -> np.ndarray:
    """Output of one inverter for each input. Its current falls steadily with the output, so halving finds it."""
    low, high = np.zeros_like(inputs, dtype=float), np.full_like(inputs, cell.vdd_v, dtype=float)
    for _ in range(45):
        middle = (low + high) / 2
        rising = node_current(cell, inputs, middle, bitline, wordline, shift) > 0
        low, high = np.where(rising, middle, low), np.where(rising, high, middle)
    return (low + high) / 2


def lobes(cell: Cell, wordline: float, bitline_q: float, bitline_qb: float, shifts=(0.0,) * 6, points: int = 301):
    """Side of the largest square in each opening of the butterfly plot, and the two curves.

    Seevinck's method: seen along the diagonal, the two corners of a square that touch
    the curves lie on one line, a distance of side * sqrt(2) apart.
    The first opening belongs to a stored 1 (Q high), the second to a stored 0.
    """
    x = np.linspace(0.0, cell.vdd_v, points)
    qb = transfer_curve(cell, x, wordline, bitline_qb, shifts[3:])  # Q drives inverter B
    q = transfer_curve(cell, x, wordline, bitline_q, shifts[:3])    # Q-bar drives inverter A
    # Along each curve, Q - Qbar rises (first) and falls (second), so both can be read at equal Q - Qbar.
    along_b, along_a = x - qb, (q - x)[::-1]
    u = np.linspace(max(along_b[0], along_a[0]), min(along_b[-1], along_a[-1]), 4 * points)
    gap = np.interp(u, along_a, (q + x)[::-1]) - np.interp(u, along_b, x + qb)
    return max(float(gap.max()), 0.0) / 2, max(float(-gap.min()), 0.0) / 2, x, qb, q


def extract_snm(cell: Cell, mode: str = "hold", points: int = 301, shifts=(0.0,) * 6) -> dict:
    cell.validate()
    one, zero, x, qb, q = lobes(cell, *bias(cell, mode), shifts, points)
    snm = min(one, zero)
    return {"mode": mode, "snm_v": snm, "snm_over_vdd": snm / cell.vdd_v, "lobe_snm_v": (one, zero),
            "input_v": x, "qb_from_q_v": qb, "q_from_qb_v": q}


def write_margin(cell: Cell, shifts=(0.0,) * 6, points: int = 301) -> float:
    """Bit line voltage at which the cell lets go of a stored 1, while the other bit line stays at the supply.

    The higher, the easier the write. Zero means that it cannot be written at all.
    """
    cell.validate()
    v = cell.vdd_v

    def still_holds(bitline: float) -> bool:
        one, _, _, _, _ = lobes(cell, v, bitline, v, shifts, points)
        return one > 1e-6 * v

    if still_holds(0.0):
        return 0.0
    low, high = 0.0, v
    for _ in range(18):
        middle = (low + high) / 2
        low, high = (low, middle) if still_holds(middle) else (middle, high)
    return (low + high) / 2


def mismatch(cell: Cell, sigma_v: float = 0.025, cells: int = 300, seed: int = 108, points: int = 121) -> dict:
    """Margins of many cells whose six transistors each have their own random threshold."""
    cell.validate()
    if not math.isfinite(sigma_v) or sigma_v < 0 or cells < 2:
        raise ValueError("threshold spread must be finite and nonnegative, for at least two cells")
    shifts = np.random.default_rng(seed).normal(0.0, sigma_v, (cells, 6))
    result = {mode: np.array([extract_snm(cell, mode, points, s)["snm_v"] for s in shifts]) for mode in ("hold", "read")}
    result["write"] = np.array([write_margin(cell, s, points) for s in shifts])
    return result


def sigmas_to_failure(margins: np.ndarray) -> float:
    """Average margin in units of its spread. Large memories need about six."""
    spread = float(np.std(margins, ddof=1))
    return float(np.mean(margins)) / spread if spread > 0 else math.inf


def simulate(cell: Cell, mode: str = "hold", duration_ns: float = 5.0, initial: tuple[float, float] | None = None,
             noise_v: float = 0.0, bitline_q_v: float | None = None) -> dict:
    """Both nodes over time. `noise_v` is added in front of both inverters, in the direction that upsets a stored 1."""
    cell.validate()
    wordline, bitline_q, bitline_qb = bias(cell, mode)
    if bitline_q_v is not None:
        bitline_q = bitline_q_v
    v = cell.vdd_v
    start = (v, 0.0) if initial is None else initial

    def rhs(_, state):
        q, qb = np.clip(state, 0.0, v)
        return [float(node_current(cell, qb + noise_v, q, bitline_q, wordline)) / cell.node_cap_f,
                float(node_current(cell, q - noise_v, qb, bitline_qb, wordline)) / cell.node_cap_f]

    t = np.linspace(0, duration_ns * 1e-9, 501)
    sol = solve_ivp(rhs, (t[0], t[-1]), start, t_eval=t, rtol=1e-7, atol=1e-10, method="LSODA")
    if not sol.success:
        raise ArithmeticError(sol.message)
    q, qb = sol.y
    return {"mode": mode, "time_ns": sol.t * 1e9, "q_v": q, "qb_v": qb, "final_q_v": float(q[-1]), "final_qb_v": float(qb[-1]),
            "stored_bit": int(q[-1] > qb[-1])}
