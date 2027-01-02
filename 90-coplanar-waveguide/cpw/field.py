"""Numerical check of the impedance formula.

Solves for the electric potential on a cross-section of the board by finite
differences, without the formula's assumptions about how the field divides
between air and board. The metal is rectangular and has its real thickness.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

from .model import ETA0_OHM, Geometry


def _axis(points: list[float], finest: float, coarsest: float) -> np.ndarray:
    """Grid lines through the given points, close together near each point."""
    lines = [0.0]
    for start, end in zip(points[:-1], points[1:]):
        length, steps, at, step = end - start, [0.0], 0.0, min(finest, (end - start) / 4)
        while at + step < length / 2:
            at += step
            steps.append(at)
            step = min(step * 1.15, coarsest)
        half = np.array(steps)
        inner = np.unique(np.concatenate((half, [length / 2], length - half)).round(12))
        lines.extend(start + inner[1:])
    return np.array(lines)


def field_solution(geometry: Geometry = Geometry(), finest_mm: float | None = None) -> tuple[float, float]:
    """Impedance and effective permittivity of the cross-section. Half of it is solved, by symmetry."""
    geometry.validate()
    g = geometry
    height, metal = g.substrate_height_mm, g.copper_thickness_mm
    slot_end = g.width_mm / 2 + g.gap_mm
    size = max(g.width_mm + 2 * g.gap_mm, height)
    smallest = min(g.width_mm, g.gap_mm, height)
    finest = smallest / 250 if finest_mm is None else finest_mm
    x = _axis([0.0, g.width_mm / 2, slot_end, slot_end + g.coplanar_ground_width_mm,
               slot_end + g.coplanar_ground_width_mm + 4 * size], finest, size / 6)
    levels = [0.0, height] + ([height + metal] if metal else []) + [height + metal + 8 * size]
    y = _axis(levels, finest, size / 6)
    nx, ny = len(x), len(y)
    dx, dy = np.diff(x), np.diff(y)
    xx, yy = np.meshgrid(x, y, indexing="ij")
    near = 1e-9
    layer = (yy > height - near) & (yy < height + metal + near)
    strip = layer & (xx < g.width_mm / 2 + near)
    ground = (layer & (xx > slot_end - near) & (xx < slot_end + g.coplanar_ground_width_mm + near)) \
        | (yy < near) | (yy > y[-1] - near) | (xx > x[-1] - near)
    fixed = (strip | ground).ravel()
    nodes = np.arange(nx * ny).reshape(nx, ny)

    def energy(permittivity: float) -> float:
        """Capacitance per length of the whole line, relative to that of free space."""
        cell = np.ones((nx - 1, ny - 1))
        cell[:, (y[:-1] + y[1:]) / 2 < height] = permittivity
        across, up = np.zeros((nx - 1, ny)), np.zeros((nx, ny - 1))
        across[:, :-1] += cell * dy / 2
        across[:, 1:] += cell * dy / 2
        up[:-1] += cell * dx[:, None] / 2
        up[1:] += cell * dx[:, None] / 2
        link = np.concatenate(((across / dx[:, None]).ravel(), (up / dy).ravel()))
        a = np.concatenate((nodes[:-1].ravel(), nodes[:, :-1].ravel()))
        b = np.concatenate((nodes[1:].ravel(), nodes[:, 1:].ravel()))
        matrix = coo_matrix((np.concatenate((link, link, -link, -link)),
                             (np.concatenate((a, b, a, b)), np.concatenate((a, b, b, a)))),
                            shape=(nx * ny, nx * ny)).tocsr()
        potential = strip.ravel().astype(float)
        free = ~fixed
        potential[free] = spsolve(matrix[free][:, free], -matrix[free][:, fixed] @ potential[fixed])
        return 2.0 * float(potential @ (matrix @ potential))

    empty, filled = energy(1.0), energy(g.relative_permittivity)
    return ETA0_OHM / math.sqrt(empty * filled), filled / empty
