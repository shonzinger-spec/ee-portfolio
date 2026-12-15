from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

from .pa import MemoryPolynomialPA, memory_polynomial


@dataclass(frozen=True)
class DPDModel:
    orders: tuple[int, ...]
    memory_depth: int
    coefficients: np.ndarray


def _basis(signal: np.ndarray, orders: tuple[int, ...], memory_depth: int) -> tuple[np.ndarray, np.ndarray]:
    x = np.asarray(signal, dtype=np.complex128)
    start = memory_depth - 1
    rows = len(x) - start
    if rows <= 0:
        raise ValueError("waveform is shorter than DPD memory")
    columns = []
    for delay in range(memory_depth):
        delayed = x[start-delay:len(x)-delay if delay else len(x)]
        for order in orders:
            columns.append(delayed * np.abs(delayed) ** (order - 1))
    return np.column_stack(columns), x[start:]


def fit_indirect_learning(pa_input: np.ndarray, pa_output: np.ndarray,
                          orders: tuple[int, ...] = (1, 3, 5), memory_depth: int = 3,
                          ridge: float = 1e-8) -> DPDModel:
    """Fit the postdistorter P(y)≈x by regularized complex least squares (ILA)."""
    if (len(pa_input) != len(pa_output) or memory_depth < 1 or not math.isfinite(ridge)
            or ridge < 0 or not orders or any(order < 1 or order % 2 == 0 for order in orders)):
        raise ValueError("input/output lengths must match; memory and ridge must be valid")
    design, _ = _basis(pa_output, orders, memory_depth)
    target = np.asarray(pa_input, dtype=np.complex128)[memory_depth - 1:]
    scales = np.maximum(np.sqrt(np.mean(np.abs(design) ** 2, axis=0)), 1e-12)
    scaled = design / scales
    if ridge:
        augmented = np.vstack((scaled, np.sqrt(ridge) * np.eye(scaled.shape[1])))
        augmented_target = np.concatenate((target, np.zeros(scaled.shape[1], dtype=np.complex128)))
        scaled_coefficients = np.linalg.lstsq(augmented, augmented_target, rcond=None)[0]
    else:
        scaled_coefficients = np.linalg.lstsq(scaled, target, rcond=None)[0]
    coefficients = scaled_coefficients / scales
    return DPDModel(orders, memory_depth, coefficients)


def apply_dpd(signal: np.ndarray, model: DPDModel) -> np.ndarray:
    design, _ = _basis(signal, model.orders, model.memory_depth)
    start = model.memory_depth - 1
    out = np.zeros(len(signal), dtype=np.complex128)
    out[start:] = design @ model.coefficients
    return out


def train_and_apply(signal: np.ndarray, pa: MemoryPolynomialPA,
                    orders: tuple[int, ...] = (1, 3, 5), memory_depth: int = 3,
                    ridge: float = 1e-8) -> tuple[np.ndarray, np.ndarray, DPDModel]:
    baseline = memory_polynomial(signal, pa)
    model = fit_indirect_learning(signal, baseline, orders, memory_depth, ridge)
    predistorted = apply_dpd(signal, model)
    return predistorted, memory_polynomial(predistorted, pa), model
