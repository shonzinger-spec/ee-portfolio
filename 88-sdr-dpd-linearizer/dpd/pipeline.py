from __future__ import annotations

import numpy as np

from .linearizer import DPDModel, apply_dpd, fit_indirect_learning
from .metrics import SpectralMetrics, measure
from .pa import MemoryPolynomialPA, memory_polynomial


def adapt_indirect_learning(train: np.ndarray, pa: MemoryPolynomialPA, iterations: int = 4,
                            orders: tuple[int, ...] = (1, 3, 5), memory_depth: int = 3,
                            ridge: float = 1e-8, fft_size: int = 256,
                            cyclic_prefix: int = 32) -> tuple[DPDModel, list[dict[str, float | int]]]:
    """Adapt coefficients from training captures, accepting only ACLR-improving updates."""
    if iterations < 1:
        raise ValueError("at least one adaptation iteration is required")
    baseline = memory_polynomial(train, pa)
    best_acl = measure(baseline, train, fft_size=fft_size, cyclic_prefix=cyclic_prefix).worst_aclr_db
    best = DPDModel(orders, memory_depth, np.array([1.0+0j] + [0j]*(len(orders)*memory_depth-1)))
    current_output = baseline
    history: list[dict[str, float | int]] = [{"iteration": 0, "training_worst_aclr_db": best_acl, "accepted": 1}]
    for iteration in range(1, iterations+1):
        candidate = fit_indirect_learning(train, current_output, orders, memory_depth, ridge)
        candidate_drive = apply_dpd(train, candidate)
        candidate_output = memory_polynomial(candidate_drive, pa)
        candidate_acl = measure(candidate_output, train, fft_size=fft_size, cyclic_prefix=cyclic_prefix).worst_aclr_db
        accepted = int(candidate_acl < best_acl - 1e-6)
        history.append({"iteration": iteration, "training_worst_aclr_db": candidate_acl, "accepted": accepted})
        if not accepted:
            break
        best = candidate
        current_output = candidate_output
        best_acl = candidate_acl
    return best, history


def evaluate_holdout(train: np.ndarray, validation: np.ndarray, pa: MemoryPolynomialPA,
                     iterations: int = 4, orders: tuple[int, ...] = (1, 3, 5),
                     memory_depth: int = 3, ridge: float = 1e-8,
                     fft_size: int = 256, cyclic_prefix: int = 32) -> dict[str, object]:
    model, history = adapt_indirect_learning(train, pa, iterations, orders, memory_depth, ridge,
                                             fft_size, cyclic_prefix)
    baseline = memory_polynomial(validation, pa)
    predistorted = apply_dpd(validation, model)
    corrected = memory_polynomial(predistorted, pa)
    return {
        "model": model,
        "history": history,
        "baseline_validation_output": baseline,
        "dpd_drive": predistorted,
        "dpd_validation_output": corrected,
        "baseline_metrics": measure(baseline, validation, fft_size=fft_size, cyclic_prefix=cyclic_prefix),
        "dpd_metrics": measure(corrected, validation, fft_size=fft_size, cyclic_prefix=cyclic_prefix),
    }
