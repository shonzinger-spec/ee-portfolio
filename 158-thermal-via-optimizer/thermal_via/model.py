"""Reduced 3D resistive thermal mesh with via-barrel links and greedy placement."""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve


@dataclass(frozen=True)
class Config:
    nx: int = 13
    ny: int = 13
    dx_m: float = 0.004
    layer_count: int = 3
    board_thickness_m: float = 0.0016
    copper_thickness_m: float = 35e-6
    k_copper_w_mk: float = 385.0
    k_fr4_w_mk: float = 0.30
    via_drill_m: float = 0.00030
    via_plating_m: float = 25e-6
    power_w: float = 12.0
    ambient_c: float = 25.0
    top_convection_w_m2k: float = 8.0
    chassis_contact_w_m2k: float = 500.0
    junction_to_pad_k_w: float = 2.0
    pad_center_xy: tuple[int, int] = (6, 6)
    pad_width_cells: int = 3
    candidate_radius_cells: int = 4
    via_budget: int = 8
    via_min_spacing_cells: float = 2.0

    def validate(self) -> None:
        if self.nx < 7 or self.ny < 7 or self.layer_count < 2:
            raise ValueError("mesh needs at least 7x7 cells and two copper layers")
        positive = (self.dx_m, self.board_thickness_m, self.copper_thickness_m, self.k_copper_w_mk,
                    self.k_fr4_w_mk, self.via_drill_m, self.via_plating_m, self.power_w,
                    self.junction_to_pad_k_w, self.chassis_contact_w_m2k)
        if not all(math.isfinite(v) and v > 0 for v in positive):
            raise ValueError("dimensions, conductivities, power and chassis coupling must be finite and positive")
        if not math.isfinite(self.ambient_c) or self.top_convection_w_m2k < 0:
            raise ValueError("ambient must be finite and convection non-negative")
        if self.via_budget < 0 or self.candidate_radius_cells < 0 or self.via_min_spacing_cells < 1:
            raise ValueError("via budget/radius must be non-negative and minimum spacing at least one cell")
        if self.via_drill_m + 2 * self.via_plating_m >= self.dx_m:
            raise ValueError("via outer diameter must be smaller than the mesh cell")
        x, y = self.pad_center_xy
        if not (2 <= x < self.nx - 2 and 2 <= y < self.ny - 2):
            raise ValueError("pad center must leave room for candidate sites inside the mesh")
        if self.pad_width_cells < 1 or self.pad_width_cells % 2 != 1:
            raise ValueError("pad width must be a positive odd number of cells")
        half = self.pad_width_cells // 2
        if x - half < 0 or x + half >= self.nx or y - half < 0 or y + half >= self.ny:
            raise ValueError("component pad extends outside the mesh")


@dataclass
class Result:
    config: Config
    temperatures_c: np.ndarray  # layer, y, x
    vias_xy: tuple[tuple[int, int], ...]
    junction_proxy_c: float
    pad_temperature_c: float
    heat_input_w: float
    heat_to_ambient_w: float


def via_conductance_w_k(config: Config) -> float:
    """Copper-barrel conductance k*A/L; via fill is intentionally omitted."""
    area = math.pi / 4.0 * ((config.via_drill_m + 2 * config.via_plating_m) ** 2 - config.via_drill_m ** 2)
    return config.k_copper_w_mk * area / config.board_thickness_m


def _index(layer: int, y: int, x: int, nx: int, ny: int) -> int:
    return layer * nx * ny + y * nx + x


def solve(config: Config, vias_xy: tuple[tuple[int, int], ...] = ()) -> Result:
    """Solve K(T - Tamb)=P for a three-dimensional layered conductance graph."""
    config.validate()
    if len(set(vias_xy)) != len(vias_xy):
        raise ValueError("via positions must be unique")
    cx, cy = config.pad_center_xy
    for x, y in vias_xy:
        if not (0 <= x < config.nx and 0 <= y < config.ny):
            raise ValueError("via coordinate outside mesh")

    nx, ny, nl = config.nx, config.ny, config.layer_count
    nxy = nx * ny
    size = nl * nxy
    diagonal = np.zeros(size, dtype=np.float64)
    rhs = np.zeros(size, dtype=np.float64)
    rows: list[int] = []
    cols: list[int] = []
    data: list[float] = []

    def edge(a: int, b: int, conductance: float) -> None:
        diagonal[a] += conductance
        diagonal[b] += conductance
        rows.extend((a, b))
        cols.extend((b, a))
        data.extend((-conductance, -conductance))

    area = config.dx_m ** 2
    g_xy = config.k_copper_w_mk * config.copper_thickness_m
    g_z = config.k_fr4_w_mk * area / (config.board_thickness_m / (nl - 1))
    for layer in range(nl):
        for y in range(ny):
            for x in range(nx):
                here = _index(layer, y, x, nx, ny)
                if x + 1 < nx:
                    edge(here, _index(layer, y, x + 1, nx, ny), g_xy)
                if y + 1 < ny:
                    edge(here, _index(layer, y + 1, x, nx, ny), g_xy)
                if layer + 1 < nl:
                    edge(here, _index(layer + 1, y, x, nx, ny), g_z)

    g_via = via_conductance_w_k(config)
    for x, y in vias_xy:
        edge(_index(0, y, x, nx, ny), _index(nl - 1, y, x, nx, ny), g_via)

    # Every boundary path to ambient is a conductance to a fixed-temperature node.
    g_top = config.top_convection_w_m2k * area
    g_chassis = config.chassis_contact_w_m2k * area
    for y in range(ny):
        for x in range(nx):
            top = _index(0, y, x, nx, ny)
            bottom = _index(nl - 1, y, x, nx, ny)
            diagonal[top] += g_top
            rhs[top] += g_top * config.ambient_c
            diagonal[bottom] += g_chassis
            rhs[bottom] += g_chassis * config.ambient_c

    # Fixed board-edge convection on exposed perimeter; scaled by thickness and edge length.
    g_edge = config.top_convection_w_m2k * config.copper_thickness_m * config.dx_m
    for layer in range(nl):
        for y in range(ny):
            for x in range(nx):
                if x not in (0, nx - 1) and y not in (0, ny - 1):
                    continue
                i = _index(layer, y, x, nx, ny)
                diagonal[i] += g_edge
                rhs[i] += g_edge * config.ambient_c

    half = config.pad_width_cells // 2
    pad_nodes = [(x, y) for y in range(cy - half, cy + half + 1) for x in range(cx - half, cx + half + 1)]
    per_node_w = config.power_w / len(pad_nodes)
    for x, y in pad_nodes:
        rhs[_index(0, y, x, nx, ny)] += per_node_w

    rows.extend(range(size))
    cols.extend(range(size))
    data.extend(diagonal.tolist())
    matrix = coo_matrix((data, (rows, cols)), shape=(size, size)).tocsc()
    temp_rise = spsolve(matrix, rhs) - config.ambient_c
    if not np.isfinite(temp_rise).all():
        raise FloatingPointError("thermal network solve produced non-finite temperatures")
    temps = config.ambient_c + temp_rise.reshape((nl, ny, nx))
    pad_temp = max(float(temps[0, y, x]) for x, y in pad_nodes)
    junction = pad_temp + config.power_w * config.junction_to_pad_k_w
    # Recover sink heat without counting internal edge conductances.
    heat_to_ambient = float(np.sum(g_top * temp_rise[:nxy]) + np.sum(g_chassis * temp_rise[(nl - 1)*nxy:nl*nxy])
                            + sum(g_edge * temp_rise[_index(layer, y, x, nx, ny)]
                                  for layer in range(nl) for y in range(ny) for x in range(nx)
                                  if x in (0, nx - 1) or y in (0, ny - 1)))
    return Result(config, temps, tuple(vias_xy), junction, pad_temp, config.power_w, heat_to_ambient)


def candidate_sites(config: Config) -> tuple[tuple[int, int], ...]:
    config.validate()
    cx, cy = config.pad_center_xy
    r = config.candidate_radius_cells
    return tuple((x, y) for y in range(max(1, cy-r), min(config.ny-1, cy+r+1))
                 for x in range(max(1, cx-r), min(config.nx-1, cx+r+1)))


def optimize(config: Config) -> tuple[Result, list[dict[str, float | int]]]:
    """Greedily add each via at the feasible candidate minimizing junction proxy."""
    config.validate()
    selected: list[tuple[int, int]] = []
    history: list[dict[str, float | int]] = []
    best = solve(config)
    history.append({"via_count": 0, "junction_proxy_c": best.junction_proxy_c})
    sites = candidate_sites(config)
    for _ in range(config.via_budget):
        feasible = [site for site in sites if site not in selected and all(
            math.dist(site, old) >= config.via_min_spacing_cells for old in selected)]
        if not feasible:
            break
        trials = [(solve(config, tuple(selected + [site])).junction_proxy_c, site) for site in feasible]
        score, chosen = min(trials, key=lambda item: (item[0], item[1][1], item[1][0]))
        selected.append(chosen)
        best = solve(config, tuple(selected))
        # The chosen trial and recorded result must match; guard against solver nondeterminism.
        if not math.isclose(score, best.junction_proxy_c, rel_tol=1e-10, abs_tol=1e-10):
            raise RuntimeError("selected-via trial did not reproduce")
        history.append({"via_count": len(selected), "junction_proxy_c": best.junction_proxy_c})
    return best, history
