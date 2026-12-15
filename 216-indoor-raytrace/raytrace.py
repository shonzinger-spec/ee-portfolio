"""Compact 2D indoor propagation model with direct, one-bounce, and edge paths."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math

import numpy as np


@dataclass(frozen=True)
class Wall:
    start: tuple[float, float]
    end: tuple[float, float]
    transmission_db: float = 6.0
    reflection_magnitude: float = 0.55
    reflection_phase_rad: float = math.pi
    name: str = "wall"


@dataclass(frozen=True)
class Config:
    width_m: float = 20.0
    height_m: float = 12.0
    grid_m: float = 0.5
    frequency_hz: float = 6.0e9
    bandwidth_hz: float = 20.0e6
    noise_figure_db: float = 7.0
    eirp_dbm: float = 20.0
    serving_ap: tuple[float, float] = (2.0, 2.0)
    interferer_ap: tuple[float, float] = (18.0, 10.0)
    walls: tuple[Wall, ...] = (
        Wall((7.0, 0.0), (7.0, 5.1), 8.0, 0.58, math.pi, "drywall west"),
        Wall((4.0, 6.0), (15.0, 6.0), 12.0, 0.72, math.pi, "concrete center"),
        Wall((14.0, 6.0), (14.0, 12.0), 4.0, 0.42, math.pi, "glass east"),
        Wall((10.0, 8.0), (10.0, 12.0), 8.0, 0.58, math.pi, "drywall east"),
    )

    def validate(self) -> None:
        if min(self.width_m, self.height_m, self.grid_m, self.frequency_hz,
               self.bandwidth_hz) <= 0:
            raise ValueError("floor dimensions, grid, frequency, and bandwidth must be positive")
        if self.noise_figure_db < 0 or not math.isfinite(self.eirp_dbm):
            raise ValueError("noise figure must be nonnegative and EIRP finite")
        for point in (self.serving_ap, self.interferer_ap):
            if len(point) != 2 or not all(math.isfinite(value) for value in point):
                raise ValueError("AP coordinates must be finite 2D points")
            if not (0 <= point[0] <= self.width_m and 0 <= point[1] <= self.height_m):
                raise ValueError("AP must be inside floor bounds")
        for wall in self.walls:
            if wall.transmission_db < 0 or not 0 <= wall.reflection_magnitude <= 1:
                raise ValueError("wall loss must be nonnegative and reflection magnitude in [0,1]")
            if not all(math.isfinite(value) for point in (wall.start, wall.end) for value in point):
                raise ValueError("wall coordinates must be finite")
            if np.allclose(wall.start, wall.end):
                raise ValueError("wall segment must have nonzero length")
            if any(not (0 <= x <= self.width_m and 0 <= y <= self.height_m)
                   for x, y in (wall.start, wall.end)):
                raise ValueError("wall endpoints must be inside floor bounds")


def cross(a: np.ndarray, b: np.ndarray) -> float:
    return float(a[0] * b[1] - a[1] * b[0])


def segment_intersection(a, b, c, d, eps: float = 1e-10):
    """Return (path_parameter, wall_parameter, point), or None for parallel/disjoint segments."""
    a, b, c, d = map(lambda p: np.asarray(p, dtype=float), (a, b, c, d))
    r, s = b - a, d - c
    denominator = cross(r, s)
    if abs(denominator) <= eps:
        return None
    t = cross(c - a, s) / denominator
    u = cross(c - a, r) / denominator
    if eps < t < 1 - eps and -eps <= u <= 1 + eps:
        return float(t), float(u), a + t * r
    return None


def free_space_field(distance_m: float, wavelength_m: float) -> complex:
    """Unit-transmit-power field transfer under the Friis free-space model."""
    distance_m = max(float(distance_m), 0.05)
    amplitude = wavelength_m / (4 * math.pi * distance_m)
    return amplitude * np.exp(-1j * 2 * math.pi * distance_m / wavelength_m)


def knife_edge_loss_db(excess_path_m: float, wavelength_m: float) -> float:
    """P.526 approximate knife-edge loss using path-excess form of v, for one edge."""
    if wavelength_m <= 0 or excess_path_m < 0:
        raise ValueError("wavelength must be positive and excess path nonnegative")
    v = math.sqrt(2 * excess_path_m / wavelength_m)
    q = math.sqrt((v - 0.1) ** 2 + 1.0) + v - 0.1
    return max(0.0, 6.9 + 20 * math.log10(q))


def _crossed_wall_ids(a, b, walls, ignored=frozenset()) -> list[int]:
    result = []
    for i, wall in enumerate(walls):
        if i not in ignored and segment_intersection(a, b, wall.start, wall.end):
            result.append(i)
    return result


def _amplitude_transmission(wall_ids, walls) -> float:
    loss_db = sum(walls[i].transmission_db for i in wall_ids)
    return 10 ** (-loss_db / 20)


def _mirror_point(source, wall: Wall) -> np.ndarray:
    source = np.asarray(source, dtype=float)
    a, b = np.asarray(wall.start), np.asarray(wall.end)
    tangent = b - a
    foot = a + tangent * (np.dot(source - a, tangent) / np.dot(tangent, tangent))
    return 2 * foot - source


def trace_link(tx, rx, walls: tuple[Wall, ...], wavelength_m: float,
               eirp_w: float) -> dict:
    """Coherently combine direct, single-wall specular, and strongest edge path."""
    tx, rx = np.asarray(tx, dtype=float), np.asarray(rx, dtype=float)
    direct_distance = max(float(np.linalg.norm(rx - tx)), 0.05)
    blocked_ids = _crossed_wall_ids(tx, rx, walls)
    field = free_space_field(direct_distance, wavelength_m) * _amplitude_transmission(blocked_ids, walls)
    reflection_count = 0
    for index, wall in enumerate(walls):
        image = _mirror_point(tx, wall)
        hit = segment_intersection(image, rx, wall.start, wall.end)
        if hit is None:
            continue
        _, wall_t, point = hit
        if not 0 <= wall_t <= 1:
            continue
        d1 = float(np.linalg.norm(point - tx)); d2 = float(np.linalg.norm(rx - point))
        other = set(_crossed_wall_ids(tx, point, walls, {index})) | set(_crossed_wall_ids(point, rx, walls, {index}))
        loss = _amplitude_transmission(other, walls)
        coefficient = wall.reflection_magnitude * np.exp(1j * wall.reflection_phase_rad)
        field += free_space_field(d1 + d2, wavelength_m) * coefficient * loss
        reflection_count += 1

    diffraction_loss = None
    diffraction_used = False
    if blocked_ids:
        candidates = []
        for index in blocked_ids:
            wall = walls[index]
            for edge in (wall.start, wall.end):
                d1 = max(float(np.linalg.norm(np.asarray(edge) - tx)), 0.05)
                d2 = max(float(np.linalg.norm(rx - np.asarray(edge))), 0.05)
                excess = max(0.0, d1 + d2 - direct_distance)
                loss_db = knife_edge_loss_db(excess, wavelength_m)
                crossed = set(_crossed_wall_ids(tx, edge, walls, {index})) | set(_crossed_wall_ids(edge, rx, walls, {index}))
                candidate_field = (free_space_field(d1 + d2, wavelength_m)
                                   * 10 ** (-loss_db / 20)
                                   * _amplitude_transmission(crossed, walls))
                candidates.append((abs(candidate_field), candidate_field, loss_db))
        if candidates:
            _, best_field, diffraction_loss = max(candidates, key=lambda x: x[0])
            field += best_field
            diffraction_used = True
    power_w = eirp_w * abs(field) ** 2
    return {"power_w": float(power_w), "power_dbm": 10 * math.log10(max(power_w, 1e-30)) + 30,
            "los": not blocked_ids, "blocked_wall_count": len(blocked_ids),
            "reflection_paths": reflection_count, "diffraction_used": diffraction_used,
            "best_edge_loss_db": diffraction_loss}


def simulate_grid(config: Config) -> dict:
    config.validate()
    wavelength = 299_792_458.0 / config.frequency_hz
    eirp_w = 10 ** ((config.eirp_dbm - 30) / 10)
    noise_dbm = -174.0 + 10 * math.log10(config.bandwidth_hz) + config.noise_figure_db
    noise_w = 10 ** ((noise_dbm - 30) / 10)
    xs = np.arange(0, config.width_m + config.grid_m * 0.5, config.grid_m)
    ys = np.arange(0, config.height_m + config.grid_m * 0.5, config.grid_m)
    rows = []
    for y in ys:
        for x in xs:
            point = (float(x), float(y))
            signal = trace_link(config.serving_ap, point, config.walls, wavelength, eirp_w)
            interference = trace_link(config.interferer_ap, point, config.walls, wavelength, eirp_w)
            sinr = signal["power_w"] / (interference["power_w"] + noise_w)
            rows.append({"x_m": point[0], "y_m": point[1], "signal_dbm": signal["power_dbm"],
                         "interference_dbm": interference["power_dbm"],
                         "noise_dbm": noise_dbm, "sinr_db": 10 * math.log10(max(sinr, 1e-30)),
                         "los": signal["los"], "blocked_walls": signal["blocked_wall_count"],
                         "reflection_paths": signal["reflection_paths"],
                         "diffraction_used": signal["diffraction_used"]})
    return {"config": asdict(config), "wavelength_m": wavelength,
            "noise_dbm": noise_dbm, "rows": rows,
            "summary": {"grid_points": len(rows),
                        "mean_signal_dbm": float(np.mean([r["signal_dbm"] for r in rows])),
                        "min_signal_dbm": float(np.min([r["signal_dbm"] for r in rows])),
                        "mean_sinr_db": float(np.mean([r["sinr_db"] for r in rows])),
                        "min_sinr_db": float(np.min([r["sinr_db"] for r in rows])),
                        "los_share": float(np.mean([r["los"] for r in rows])),
                        "diffraction_share": float(np.mean([r["diffraction_used"] for r in rows]))}}
