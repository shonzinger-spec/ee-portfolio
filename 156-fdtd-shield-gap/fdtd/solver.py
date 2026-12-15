"""Educational 2D free-space TMz Yee FDTD solver with PEC and Mur-1 boundaries."""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

C0 = 299_792_458.0
EPS0 = 8.854_187_8128e-12
MU0 = 1.256_637_06212e-6


@dataclass(frozen=True)
class Config:
    nx: int = 240
    ny: int = 180
    dx_m: float = 0.005
    frequency_hz: float = 900e6
    steps: int = 2800
    courant_fraction: float = 0.95
    source_current_a_m2: float = 1.0e-3
    enclosure: tuple[int, int, int, int] = (60, 180, 35, 140)  # x0, x1, y0, y1
    gap_width_cells: int = 9
    source_xy: tuple[int, int] = (120, 88)
    probe_stride: int = 10

    @property
    def dt_s(self) -> float:
        return self.courant_fraction * self.dx_m / (C0 * math.sqrt(2.0))

    def validate(self) -> None:
        if self.nx < 32 or self.ny < 32 or self.steps < 10:
            raise ValueError("grid dimensions must be >= 32 and steps >= 10")
        if not math.isfinite(self.dx_m) or self.dx_m <= 0:
            raise ValueError("dx_m must be finite and positive")
        if not math.isfinite(self.frequency_hz) or self.frequency_hz <= 0:
            raise ValueError("frequency_hz must be finite and positive")
        if not 0 < self.courant_fraction <= 1:
            raise ValueError("courant_fraction must lie in (0, 1]")
        if self.courant_fraction * self.dx_m / (C0 * math.sqrt(2)) > self.dx_m / (C0 * math.sqrt(2)) * (1 + 1e-14):
            raise ValueError("time step exceeds the 2D free-space Courant limit")
        if not math.isfinite(self.source_current_a_m2):
            raise ValueError("source current must be finite")
        x0, x1, y0, y1 = self.enclosure
        if not (2 <= x0 < x1 and x1 + 3 < self.nx and 2 <= y0 < y1 < self.ny - 2):
            raise ValueError("enclosure must be inside the computational domain")
        if self.gap_width_cells < 1 or self.gap_width_cells >= y1 - y0 - 2:
            raise ValueError("gap width must be positive and smaller than the enclosure side")
        sx, sy = self.source_xy
        if not (x0 < sx < x1 and y0 < sy < y1):
            raise ValueError("source must lie inside the enclosure")
        if self.probe_stride < 1:
            raise ValueError("probe_stride must be >= 1")


@dataclass
class Result:
    config: Config
    envelope_v_m: np.ndarray
    pec_mask: np.ndarray
    inside_mask: np.ndarray
    probe_time_s: np.ndarray
    probe_inside_v_m: np.ndarray
    probe_outside_v_m: np.ndarray
    max_inside_v_m: float
    max_outside_v_m: float
    steps_completed: int

    @property
    def leakage_ratio(self) -> float:
        return self.max_outside_v_m / max(self.max_inside_v_m, np.finfo(float).tiny)


def make_masks(config: Config, *, close_gap: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Return PEC wall mask and the rectangular cavity interior mask."""
    config.validate()
    x0, x1, y0, y1 = config.enclosure
    pec = np.zeros((config.ny, config.nx), dtype=bool)
    pec[y0, x0:x1 + 1] = True
    pec[y1, x0:x1 + 1] = True
    pec[y0:y1 + 1, x0] = True
    pec[y0:y1 + 1, x1] = True
    if not close_gap:
        center = (y0 + y1) // 2
        lo = center - config.gap_width_cells // 2
        hi = lo + config.gap_width_cells
        pec[lo:hi, x1] = False
    inside = np.zeros_like(pec)
    inside[y0 + 1:y1, x0 + 1:x1] = True
    return pec, inside


def simulate(config: Config, *, close_gap: bool = False) -> Result:
    """Run a deterministic 2D TMz simulation; source is a soft z-directed current."""
    config.validate()
    pec, inside = make_masks(config, close_gap=close_gap)
    nx, ny, dx, dt = config.nx, config.ny, config.dx_m, config.dt_s
    ez = np.zeros((ny, nx), dtype=np.float64)
    hx = np.zeros((ny - 1, nx), dtype=np.float64)
    hy = np.zeros((ny, nx - 1), dtype=np.float64)
    envelope = np.zeros_like(ez)
    mur = (C0 * dt - dx) / (C0 * dt + dx)
    omega = 2 * math.pi * config.frequency_hz
    warmup = config.steps // 2
    sx, sy = config.source_xy
    x0, x1, y0, y1 = config.enclosure
    outside_probe = (x1 + 3, (y0 + y1) // 2)
    inside_probe = (sx + (x1 - sx) // 3, sy)
    t_hist: list[float] = []
    pin_hist: list[float] = []
    pout_hist: list[float] = []
    max_inside = 0.0
    max_outside = 0.0

    for n in range(config.steps):
        old = ez.copy()
        hx -= (dt / (MU0 * dx)) * (ez[1:, :] - ez[:-1, :])
        hy += (dt / (MU0 * dx)) * (ez[:, 1:] - ez[:, :-1])
        curl_h = (hy[1:-1, 1:] - hy[1:-1, :-1]) / dx - (hx[1:, 1:-1] - hx[:-1, 1:-1]) / dx
        ez[1:-1, 1:-1] += (dt / EPS0) * curl_h

        t = (n + 1) * dt
        ramp = 1.0 - math.exp(-t / (3.0 / config.frequency_hz))
        ez[sy, sx] -= (dt / EPS0) * config.source_current_a_m2 * ramp * math.sin(omega * t)

        # First-order Mur absorbing boundaries; corners are fixed to zero.
        ez[1:-1, 0] = old[1:-1, 1] + mur * (ez[1:-1, 1] - old[1:-1, 0])
        ez[1:-1, -1] = old[1:-1, -2] + mur * (ez[1:-1, -2] - old[1:-1, -1])
        ez[0, 1:-1] = old[1, 1:-1] + mur * (ez[1, 1:-1] - old[0, 1:-1])
        ez[-1, 1:-1] = old[-2, 1:-1] + mur * (ez[-2, 1:-1] - old[-1, 1:-1])
        ez[0, 0] = ez[0, -1] = ez[-1, 0] = ez[-1, -1] = 0.0
        ez[pec] = 0.0

        if n >= warmup:
            np.maximum(envelope, np.abs(ez), out=envelope)
            inside_peak = float(np.max(np.abs(ez[inside])))
            outside_values = np.abs(ez[~inside & ~pec])
            outside_peak = float(np.max(outside_values))
            max_inside = max(max_inside, inside_peak)
            max_outside = max(max_outside, outside_peak)
            if n % config.probe_stride == 0:
                t_hist.append(t)
                pin_hist.append(float(ez[inside_probe[1], inside_probe[0]]))
                pout_hist.append(float(ez[outside_probe[1], outside_probe[0]]))

    if not np.isfinite(ez).all() or not np.isfinite(envelope).all():
        raise FloatingPointError("non-finite field detected; simulation is unstable")
    return Result(config, envelope, pec, inside, np.asarray(t_hist), np.asarray(pin_hist),
                  np.asarray(pout_hist), max_inside, max_outside, config.steps)
