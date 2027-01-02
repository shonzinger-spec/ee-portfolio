from __future__ import annotations

from typing import Callable

import numpy as np

from .linearizer import DPDModel, apply_dpd, fit_indirect_learning
from .metrics import measure
from .pa import MemoryPolynomialPA, amplify, drifted
from .signal import OFDMConfig, generate_ofdm

Amplifier = Callable[[np.ndarray], np.ndarray]


def as_amplifier(pa: MemoryPolynomialPA | Amplifier) -> Amplifier:
    return (lambda x: amplify(x, pa)) if isinstance(pa, MemoryPolynomialPA) else pa


def capture(output: np.ndarray, snr_db: float, rng: np.random.Generator) -> np.ndarray:
    """What the measuring receiver sees: the amplifier output plus its own noise."""
    noise = rng.normal(size=(2, len(output)))
    level = np.sqrt(np.mean(np.abs(output)**2) / 2 / 10**(snr_db/10))
    return output + level * (noise[0] + 1j*noise[1])


def adapt_indirect_learning(train: np.ndarray, pa, iterations: int = 5,
                            orders: tuple[int, ...] = (1, 3, 5), memory_depth: int = 3,
                            ridge: float = 1e-6, fft_size: int = 256, capture_snr_db: float = 45.0,
                            seed: int = 0) -> tuple[DPDModel | None, list[dict[str, float | int]]]:
    """Measure, fit and repeat. Returns the round with the least training leakage.

    Each round fits the inverse from what was really sent into the amplifier,
    which after the first round is the corrected signal, not the original one.
    If no round beats the uncorrected amplifier, the model is None.
    """
    if iterations < 1:
        raise ValueError("at least one adaptation iteration is required")
    amplifier, rng = as_amplifier(pa), np.random.default_rng(seed)
    drive, best = train, None
    output = amplifier(drive)
    best_aclr = measure(output, train, fft_size).worst_aclr_db
    history: list[dict[str, float | int]] = [{"iteration": 0, "training_worst_aclr_db": best_aclr, "best_so_far": 1}]
    for iteration in range(1, iterations+1):
        model = fit_indirect_learning(drive, capture(output, capture_snr_db, rng), orders, memory_depth, ridge)
        drive = apply_dpd(train, model)
        output = amplifier(drive)
        aclr = measure(output, train, fft_size).worst_aclr_db
        history.append({"iteration": iteration, "training_worst_aclr_db": aclr, "best_so_far": int(aclr < best_aclr)})
        if aclr < best_aclr:
            best, best_aclr = model, aclr
    return best, history


def evaluate(model: DPDModel | None, signal: np.ndarray, pa, fft_size: int = 256) -> dict[str, object]:
    """Compare the amplifier with and without the correction on a signal it was not fitted to."""
    amplifier = as_amplifier(pa)
    drive = signal if model is None else apply_dpd(signal, model)
    baseline, corrected = amplifier(signal), amplifier(drive)
    return {"baseline_validation_output": baseline, "dpd_drive": drive, "dpd_validation_output": corrected,
            "baseline_metrics": measure(baseline, signal, fft_size), "dpd_metrics": measure(corrected, signal, fft_size)}


def evaluate_holdout(train: np.ndarray, validation: np.ndarray, pa, **settings) -> dict[str, object]:
    model, history = adapt_indirect_learning(train, pa, **settings)
    return {"model": model, "history": history, **evaluate(model, validation, pa, settings.get("fft_size", 256))}


def other_amplifier(x: np.ndarray) -> np.ndarray:
    """A saturating amplifier written with a different formula from the correction's own."""
    r = np.abs(x)
    y = x / (1 + (r / 0.85)**4)**0.25 * np.exp(0.5j * r**2 / (1 + r**2))
    return y + (0.05 - 0.02j) * np.concatenate((np.zeros(1), y[:-1]))


def robustness(pa: MemoryPolynomialPA, seed: int = 88026, signals: int = 25) -> list[dict[str, object]]:
    """How far the improvement holds outside the one published example."""
    rows = []

    def add(case: str, results: list[dict[str, object]]) -> None:
        before = [r["baseline_metrics"].worst_aclr_db for r in results]
        after = [r["dpd_metrics"].worst_aclr_db for r in results]
        gain = [b - a for b, a in zip(before, after)]
        rows.append({"case": case, "signals": len(results), "median_before_db": float(np.median(before)),
                     "median_after_db": float(np.median(after)), "median_improvement_db": float(np.median(gain)),
                     "smallest_improvement_db": float(min(gain))})

    def pair(k: int, rms: float = OFDMConfig.drive_rms) -> tuple[np.ndarray, np.ndarray]:
        return (generate_ofdm(OFDMConfig(seed=seed + 2*k, drive_rms=rms)),
                generate_ofdm(OFDMConfig(seed=seed + 2*k + 1, symbols=24, drive_rms=rms)))

    for rms in (0.15, 0.20, 0.25, 0.30, 0.35, 0.40):
        add(f"drive {rms:.2f}", [evaluate_holdout(*pair(k, rms), pa) for k in range(signals)])
    for snr in (30.0, 20.0):
        add(f"measuring receiver SNR {snr:.0f} dB",
            [evaluate_holdout(*pair(k), pa, capture_snr_db=snr) for k in range(signals)])
    add("different kind of amplifier", [evaluate_holdout(*pair(k), other_amplifier) for k in range(signals)])
    trained = [(adapt_indirect_learning(pair(k)[0], pa)[0], pair(k)[1]) for k in range(signals)]
    add("amplifier changed by 5% after fitting", [evaluate(m, v, drifted(pa, 0.05)) for m, v in trained])
    louder = [generate_ofdm(OFDMConfig(seed=seed + 2*k + 1, symbols=24, drive_rms=0.35)) for k in range(signals)]
    add("fitted at drive 0.25, used at 0.35", [evaluate(m, v, pa) for (m, _), v in zip(trained, louder)])
    return rows
