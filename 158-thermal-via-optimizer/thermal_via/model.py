"""Steady heat flow in a layered circuit board, and a search for the best places for thermal vias."""

from __future__ import annotations

from dataclasses import dataclass, fields
import json
import math
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import SuperLU, splu

Site = tuple[int, int]


@dataclass(frozen=True)
class Config:
    cell_m: float = 0.001
    nx: int = 51
    ny: int = 51
    layer_count: int = 3
    board_thickness_m: float = 0.0016
    copper_thickness_m: float = 35e-6
    k_copper_w_mk: float = 385.0
    k_fr4_w_mk: float = 0.30
    via_drill_m: float = 0.0003
    via_plating_m: float = 25e-6
    power_w: float = 12.0
    ambient_c: float = 25.0
    top_convection_w_m2k: float = 8.0
    chassis_contact_w_m2k: float = 500.0
    junction_to_pad_k_w: float = 2.0
    pad_x_cells: int = 11  # the chip's pad, in the middle of the board
    pad_y_cells: int = 11
    search_cells: int = 17  # vias may sit in a square of this width around the middle
    via_budget: int = 25
    via_spacing_m: float = 0.001  # smallest distance between via centres

    def __post_init__(self) -> None:
        for f in fields(self):
            value = getattr(self, f.name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{f.name} must be a finite number")
            if f.type == "int" and not isinstance(value, int):
                raise ValueError(f"{f.name} must be a whole number")
            if f.name not in ("ambient_c", "via_budget", "top_convection_w_m2k", "junction_to_pad_k_w") and value <= 0 or f.name != "ambient_c" and value < 0:
                raise ValueError(f"{f.name} must be positive")
        if self.layer_count < 2 or min(self.nx, self.ny) < 3:
            raise ValueError("the board needs at least two copper layers and 3 x 3 cells")
        for name, limit in (("pad_x_cells", self.nx), ("pad_y_cells", self.ny), ("search_cells", min(self.nx, self.ny))):
            if getattr(self, name) > limit or (limit - getattr(self, name)) % 2:
                raise ValueError(f"{name} must fit on the board and leave equal room on both sides")
        if max(self.cell_m, self.via_spacing_m) < self.via_drill_m + 2 * self.via_plating_m or self.cell_m < self.via_drill_m + 2 * self.via_plating_m:
            raise ValueError("a via must fit inside one cell")


@dataclass(frozen=True)
class Result:
    temperatures_c: np.ndarray  # layer, y, x
    vias: tuple[Site, ...]
    junction_c: float
    pad_max_c: float
    heat_out_w: float


def load(path: str | Path) -> Config:
    return Config(**json.loads(Path(path).read_text()))


def via_segment_w_k(c: Config) -> float:
    """Copper sleeve between two neighbouring copper layers; the filling is left out."""
    area = math.pi / 4 * ((c.via_drill_m + 2 * c.via_plating_m) ** 2 - c.via_drill_m**2)
    return c.k_copper_w_mk * area * (c.layer_count - 1) / c.board_thickness_m


def _centre(n: int, width: int) -> range:
    return range((n - width) // 2, (n + width) // 2)


def sites(c: Config) -> list[Site]:
    return [(x, y) for y in _centre(c.ny, c.search_cells) for x in _centre(c.nx, c.search_cells)]


def _network(c: Config, vias: tuple[Site, ...]) -> tuple[SuperLU, np.ndarray, np.ndarray]:
    """Conductance network, heat put in and conductance to the surroundings, per node."""
    node = np.arange(c.layer_count * c.ny * c.nx).reshape(c.layer_count, c.ny, c.nx)
    area = c.cell_m**2
    sheet = c.k_copper_w_mk * c.copper_thickness_m
    through = c.k_fr4_w_mk * area * (c.layer_count - 1) / c.board_thickness_m
    edges = [(node[:, :, :-1], node[:, :, 1:], sheet), (node[:, :-1], node[:, 1:], sheet), (node[:-1], node[1:], through)]
    edges += [(node[:-1, y, x], node[1:, y, x], via_segment_w_k(c)) for x, y in vias]
    a = np.concatenate([e[0].ravel() for e in edges])
    b = np.concatenate([e[1].ravel() for e in edges])
    g = np.concatenate([np.full(e[0].size, e[2]) for e in edges])
    outside = np.zeros(node.size)
    outside[node[0]] += c.top_convection_w_m2k * area
    outside[node[-1]] += c.chassis_contact_w_m2k * area
    heat = np.zeros(node.size)
    heat[node[0][np.ix_(_centre(c.ny, c.pad_y_cells), _centre(c.nx, c.pad_x_cells))]] = c.power_w / (c.pad_x_cells * c.pad_y_cells)
    n = node.ravel()
    matrix = coo_matrix((np.r_[g, g, -g, -g, outside], (np.r_[a, b, a, b, n], np.r_[a, b, b, a, n])))
    return splu(matrix.tocsc()), heat, outside


def solve(c: Config, vias: tuple[Site, ...] = ()) -> Result:
    if len(set(vias)) != len(vias) or any(not (0 <= x < c.nx and 0 <= y < c.ny) for x, y in vias):
        raise ValueError("vias must be on the board, each in its own cell")
    solver, heat, outside = _network(c, tuple(vias))
    rise = solver.solve(heat)
    pad = c.ambient_c + float(rise[heat > 0].max())
    return Result(c.ambient_c + rise.reshape(c.layer_count, c.ny, c.nx), tuple(vias), pad + c.power_w * c.junction_to_pad_k_w, pad, float(rise @ outside))


class Search:
    """Exact temperatures for many via patterns without solving the whole board each time.

    Only the cells where a via may go, and the cells of the pad, are kept. Adding or removing one via is a small correction.
    """

    def __init__(self, c: Config) -> None:
        self.c, self.sites = c, sites(c)
        pad = [(x, y) for y in _centre(c.ny, c.pad_y_cells) for x in _centre(c.nx, c.pad_x_cells)]
        solver, heat, _ = _network(c, ())
        nodes = [layer * c.nx * c.ny + y * c.nx + x for x, y in self.sites for layer in range(c.layer_count)]
        unit = np.zeros((len(heat), len(nodes)))
        unit[nodes, np.arange(len(nodes))] = 1
        answer = solver.solve(unit)
        # d: temperature differences along each possible via; response: how those differences react to heat carried by another via.
        def along(v: np.ndarray) -> np.ndarray:
            v = v.reshape(len(self.sites), c.layer_count, *v.shape[1:])
            return v[:, :-1] - v[:, 1:]
        self.segments = c.layer_count - 1
        rise = solver.solve(heat)
        pad_nodes = [y * c.nx + x for x, y in pad]
        self.pad0, self.d0 = rise[pad_nodes], along(rise[nodes]).reshape(-1)
        self.pad_response = along(answer[pad_nodes].T).reshape(-1, len(pad_nodes)).T
        self.response = along(along(answer[nodes]).reshape(-1, len(nodes)).T).reshape(-1, len(self.d0)).T
        self.resistance = np.eye(len(self.d0)) / via_segment_w_k(c)
        self.near = np.array([[math.dist(a, b) * c.cell_m < c.via_spacing_m - 1e-9 for b in self.sites] for a in self.sites])

    def _rows(self, chosen: list[int]) -> np.ndarray:
        return (np.array(chosen, dtype=int)[:, None] * self.segments + np.arange(self.segments)).ravel()

    @staticmethod
    def score(rise: np.ndarray, sharpness: float) -> np.ndarray:
        """Largest rise over the pad, or a smooth stand-in for it that also counts the next hottest places."""
        top = rise.max(axis=0)
        return top if math.isinf(sharpness) else top * np.mean((rise / top) ** sharpness, axis=0) ** (1 / sharpness)

    def hottest(self, chosen: list[int], sharpness: float = math.inf) -> float:
        """Largest temperature rise under the pad with vias at these sites."""
        s = self._rows(chosen)
        flow = np.linalg.solve(self.response[np.ix_(s, s)] + self.resistance[np.ix_(s, s)], self.d0[s])
        return float(self.score(self.pad0 - self.pad_response[:, s] @ flow, sharpness))

    def best_addition(self, chosen: list[int], sharpness: float = math.inf) -> tuple[float, int] | None:
        """The one further via that helps most, tried at every allowed site."""
        s, m = self._rows(chosen), self.segments
        inverse = np.linalg.inv(self.response[np.ix_(s, s)] + self.resistance[np.ix_(s, s)])
        d = self.d0 - self.response[:, s] @ (inverse @ self.d0[s])
        pad = self.pad0 - self.pad_response[:, s] @ (inverse @ self.d0[s])
        free = np.flatnonzero(~self.near[:, chosen].any(axis=1)) if chosen else np.arange(len(self.sites))
        if not len(free):
            return None
        rows = free[:, None] * m + np.arange(m)
        cross, pad_cross = self.response[:, s] @ inverse, self.pad_response[:, s] @ inverse
        own = self.response[rows[:, :, None], rows[:, None, :]] - np.einsum("nas,nbs->nab", cross[rows], self.response[:, s][rows])
        flow = np.linalg.solve(own + np.eye(m) / via_segment_w_k(self.c), d[rows][:, :, None])[:, :, 0]
        reaction = self.pad_response[:, rows] - np.einsum("ps,nas->pna", pad_cross, self.response[:, s][rows])
        hot = self.score(pad[:, None] - np.einsum("pna,na->pn", reaction, flow), sharpness)
        k = int(np.argmin(np.round(hot, 9)))  # among equals, the first
        return float(hot[k]), int(free[k])


def _settle(search: Search, chosen: list[int]) -> tuple[float, list[int]]:
    """Move vias one at a time for as long as that helps: first on the smooth score, which gets stuck less easily."""
    for sharpness in (10.0, 40.0, math.inf):
        best, moved = search.hottest(chosen, sharpness), True
        while moved:
            moved = False
            for k in range(len(chosen)):
                value, site = search.best_addition(chosen[:k] + chosen[k + 1:], sharpness)
                if value < best - 1e-6:
                    best, chosen, moved = value, [*chosen[:k], *chosen[k + 1:], site], True
    return best, chosen


def optimize(c: Config) -> list[Result]:
    """Best pattern found for 0, 1, 2 ... vias.

    Going up, each pattern starts from the one before plus its best further via. Going down, it starts from the one after
    minus any one via. Not proof of the very best pattern.
    """
    search = Search(c)
    best = [(search.hottest([]), [])]
    while len(best) <= c.via_budget and (found := search.best_addition(best[-1][1])):
        best.append(_settle(search, [*best[-1][1], found[1]]))
    for n in range(len(best) - 2, 0, -1):
        above = best[n + 1][1]
        start = min((above[:k] + above[k + 1:] for k in range(n + 1)), key=search.hottest)
        best[n] = min(best[n], _settle(search, start), key=lambda item: item[0])
    return [solve(c, tuple(search.sites[k] for k in chosen)) for _, chosen in best]


def even_pattern(c: Config, side: int) -> tuple[Site, ...]:
    """side x side vias spread evenly under the pad."""
    def places(n: int, width: int) -> list[int]:
        start = _centre(n, width).start
        return [start + int((i + .5) * width / side) for i in range(side)]
    return tuple((x, y) for y in places(c.ny, c.pad_y_cells) for x in places(c.nx, c.pad_x_cells))
