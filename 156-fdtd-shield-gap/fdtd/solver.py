"""2D free-space TMz Yee FDTD solver with ideal metal walls and first-order Mur boundaries."""

from __future__ import annotations

from dataclasses import dataclass, fields
import math

import numpy as np

C0 = 299_792_458.0
EPS0 = 8.854_187_8128e-12
MU0 = 1.256_637_06212e-6
BOXES = ("open", "closed", "none")  # with the gap, without it, and no box at all
WINDOW_PERIODS = 4  # amplitudes are taken over this many periods of the source


@dataclass(frozen=True)
class Config:
    nx: int = 240
    ny: int = 180
    dx_m: float = 0.005
    frequency_hz: float = 900e6
    max_steps: int = 20000
    settle_tolerance: float = 0.002  # largest change from one window to the next, as a share of the amplitude
    courant_fraction: float = 0.95
    source_current_a_m2: float = 1.0e-3
    enclosure: tuple[int, int, int, int] = (60, 180, 35, 140)  # x0, x1, y0, y1
    gap_width_cells: int = 9
    source_xy: tuple[int, int] = (120, 88)
    far_probe_xy: tuple[int, int] = (225, 88)
    probe_stride: int = 10
    absorption_s_m: float = 1.0e-3  # conductivity of the space inside the box, standing in for its contents

    def __post_init__(self) -> None:
        for name, length in (("enclosure", 4), ("source_xy", 2), ("far_probe_xy", 2)):
            object.__setattr__(self, name, tuple(getattr(self, name)))
            if len(getattr(self, name)) != length:
                raise ValueError(f"{name} needs {length} values")
        for item in fields(self):
            value = getattr(self, item.name)
            whole = item.type in ("int", "tuple[int, int]", "tuple[int, int, int, int]")
            for v in value if isinstance(value, tuple) else (value,):
                if isinstance(v, bool) or not isinstance(v, int if whole else (int, float)) or not math.isfinite(v) or v < 0 or v == 0 and item.name != "absorption_s_m":
                    raise ValueError(f"{item.name} must be {'whole and ' if whole else ''}positive")
        if self.nx < 32 or self.ny < 32:
            raise ValueError("grid dimensions must be at least 32")
        if self.courant_fraction > 1:
            raise ValueError("courant_fraction must lie in (0, 1]")
        if self.settle_tolerance >= 0.5:
            raise ValueError("settle_tolerance must be below 0.5")
        if self.cells_per_wavelength < 15:
            raise ValueError("dx_m is too coarse: at least 15 cells per wavelength are needed")
        x0, x1, y0, y1 = self.enclosure
        if not (2 <= x0 < x1 and x1 + 5 < self.nx and 2 <= y0 < y1 < self.ny - 2):
            raise ValueError("enclosure must be inside the computational domain")
        if self.gap_width_cells >= y1 - y0 - 2:
            raise ValueError("gap width must be smaller than the enclosure side")
        sx, sy = self.source_xy
        if not (x0 < sx < x1 - 2 and y0 < sy < y1):
            raise ValueError("source must lie inside the enclosure")
        px, py = self.far_probe_xy
        if not (px < self.nx - 1 and py < self.ny - 1) or x0 <= px <= x1 and y0 <= py <= y1:
            raise ValueError("far probe must lie outside the enclosure and inside the grid")

    @property
    def dt_s(self) -> float:
        return self.courant_fraction * self.dx_m / (C0 * math.sqrt(2.0))

    @property
    def cells_per_wavelength(self) -> float:
        return C0 / self.frequency_hz / self.dx_m

    @property
    def probes(self) -> dict[str, tuple[int, int]]:
        """Inside, just outside the gap, and farther away, as (x, y)."""
        _, x1, y0, y1 = self.enclosure
        sx, sy = self.source_xy
        return {"inside": (sx + max(1, (x1 - sx) // 3), sy), "gap": (x1 + 3, (y0 + y1) // 2), "far": self.far_probe_xy}


@dataclass
class Result:
    config: Config
    box: str
    amplitude_v_m: np.ndarray  # of the field at the source's frequency
    metal: np.ndarray
    history_time_s: np.ndarray
    history_v_m: dict[str, np.ndarray]
    steps: int
    settled: bool
    last_change: float

    def at(self, probe: str) -> float:
        x, y = self.config.probes[probe]
        return float(self.amplitude_v_m[y, x])


def walls(config: Config, box: str) -> np.ndarray:
    """Cells of ideal metal."""
    if box not in BOXES:
        raise ValueError(f"box must be one of {', '.join(BOXES)}")
    metal = np.zeros((config.ny, config.nx), dtype=bool)
    if box == "none":
        return metal
    x0, x1, y0, y1 = config.enclosure
    metal[y0:y1 + 1, x0:x1 + 1] = True
    metal[y0 + 1:y1, x0 + 1:x1] = False
    if box == "open":
        low = (y0 + y1) // 2 - config.gap_width_cells // 2
        metal[low:low + config.gap_width_cells, x1] = False
    return metal


def outside(config: Config, distance: int = 10) -> np.ndarray:
    """Cells at least this far from the box and from the edge of the grid."""
    x0, x1, y0, y1 = config.enclosure
    region = np.zeros((config.ny, config.nx), dtype=bool)
    region[distance:-distance, distance:-distance] = True
    region[max(0, y0 - distance):y1 + distance + 1, max(0, x0 - distance):x1 + distance + 1] = False
    return region


def simulate(config: Config, box: str = "open") -> Result:
    """Run until the field at all probes repeats itself from one window of periods to the next."""
    metal = walls(config, box)
    nx, ny, dx, dt = config.nx, config.ny, config.dx_m, config.dt_s
    ez, hx, hy = np.zeros((ny, nx)), np.zeros((ny - 1, nx)), np.zeros((ny, nx - 1))
    mur = (C0 * dt - dx) / (C0 * dt + dx)
    omega = 2 * math.pi * config.frequency_hz
    loss = np.zeros_like(ez)
    if box != "none":
        x0, x1, y0, y1 = config.enclosure
        loss[y0 + 1:y1, x0 + 1:x1] = config.absorption_s_m * dt / (2 * EPS0)
    keep, gain = ((1 - loss) / (1 + loss))[1:-1, 1:-1], 1 / (1 + loss)
    sx, sy = config.source_xy
    window = round(WINDOW_PERIODS / config.frequency_hz / dt)
    if config.max_steps < 2 * window:
        raise ValueError("max_steps is too small for two windows")
    probes = config.probes
    places = tuple(np.array([(y, x) for x, y in probes.values()]).T)
    times, seen = [], []
    cosine, sine = np.zeros_like(ez), np.zeros_like(ez)
    amplitude, previous, change, settled = np.zeros_like(ez), None, math.inf, False

    for n in range(1, config.max_steps + 1):
        old = ez.copy()
        hx -= (dt / (MU0 * dx)) * (ez[1:, :] - ez[:-1, :])
        hy += (dt / (MU0 * dx)) * (ez[:, 1:] - ez[:, :-1])
        ez[1:-1, 1:-1] = keep * ez[1:-1, 1:-1] + gain[1:-1, 1:-1] * (dt / (EPS0 * dx)) * (
            hy[1:-1, 1:] - hy[1:-1, :-1] - hx[1:, 1:-1] + hx[:-1, 1:-1])
        t = n * dt
        ramp = 1.0 - math.exp(-t * config.frequency_hz / 3)
        ez[sy, sx] -= gain[sy, sx] * (dt / EPS0) * config.source_current_a_m2 * ramp * math.sin(omega * (t - dt / 2))
        # Waves leave through the edges; the corners are kept at zero.
        ez[1:-1, 0] = old[1:-1, 1] + mur * (ez[1:-1, 1] - old[1:-1, 0])
        ez[1:-1, -1] = old[1:-1, -2] + mur * (ez[1:-1, -2] - old[1:-1, -1])
        ez[0, 1:-1] = old[1, 1:-1] + mur * (ez[1, 1:-1] - old[0, 1:-1])
        ez[-1, 1:-1] = old[-2, 1:-1] + mur * (ez[-2, 1:-1] - old[-1, 1:-1])
        ez[0, 0] = ez[0, -1] = ez[-1, 0] = ez[-1, -1] = 0.0
        ez[metal] = 0.0

        cosine += ez * math.cos(omega * t)
        sine += ez * math.sin(omega * t)
        if n % config.probe_stride == 0:
            times.append(t)
            seen.append(ez[places])
        if n % window == 0:
            amplitude = 2 / window * np.hypot(cosine, sine)
            cosine[:], sine[:] = 0.0, 0.0
            now = amplitude[places]
            if not np.isfinite(now).all():
                raise FloatingPointError("non-finite field detected; simulation is unstable")
            if previous is not None:
                change = float(np.max(np.abs(now - previous) / np.maximum(now, 1e-300)))
                settled = change < config.settle_tolerance
            previous = now
            if settled:
                break
    return Result(config, box, amplitude, metal, np.array(times), dict(zip(probes, np.array(seen).T)), n, settled, change)


def shielding_db(free: Result, boxed: Result) -> np.ndarray:
    """How much weaker the field is with the box than without it, in dB, for every cell."""
    return 20 * np.log10(np.maximum(free.amplitude_v_m, 1e-300) / np.maximum(boxed.amplitude_v_m, 1e-300))
