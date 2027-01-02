from __future__ import annotations

from dataclasses import dataclass, replace
import math
import numpy as np


@dataclass(frozen=True)
class MemoryPolynomialPA:
    orders: tuple[int, ...]
    coefficients: tuple[tuple[complex, ...], ...]
    name: str = "illustrative-memory-polynomial-with-limit"
    input_limit: float = 1.0

    def validate(self) -> None:
        if not self.orders or len(self.orders) != len(self.coefficients):
            raise ValueError("one coefficient row is required for each nonlinear order")
        if any(order < 1 or order % 2 == 0 for order in self.orders):
            raise ValueError("memory-polynomial orders must be positive odd integers")
        if len({len(row) for row in self.coefficients}) != 1 or not self.coefficients[0]:
            raise ValueError("coefficient rows must have the same nonzero memory length")
        if not all(math.isfinite(value.real) and math.isfinite(value.imag)
                   for row in self.coefficients for value in row):
            raise ValueError("PA coefficients must be finite")
        if not math.isfinite(self.input_limit) or self.input_limit <= 0:
            raise ValueError("PA input limit must be positive")

    @property
    def memory_depth(self) -> int:
        return len(self.coefficients[0])


def default_pa() -> MemoryPolynomialPA:
    model = MemoryPolynomialPA(
        orders=(1, 3, 5),
        coefficients=(
            (1.00+0.025j, 0.045-0.018j, 0.012+0.008j),
            (-0.42+0.16j, 0.045-0.035j, 0.016+0.014j),
            (0.13-0.055j, -0.018+0.020j, 0.006-0.007j),
        ),
    )
    model.validate()
    return model


def memory_polynomial(signal: np.ndarray, model: MemoryPolynomialPA) -> np.ndarray:
    model.validate()
    x = np.asarray(signal, dtype=np.complex128)
    y = np.zeros_like(x)
    for order, taps in zip(model.orders, model.coefficients):
        nonlinear = x * np.abs(x) ** (order - 1)
        for delay, coefficient in enumerate(taps):
            if delay == 0:
                delayed = nonlinear
            else:
                delayed = np.concatenate((np.zeros(delay, dtype=np.complex128), nonlinear[:-delay]))[:len(x)]
            y += coefficient * delayed
    return y


def limit_envelope(signal: np.ndarray, limit: float) -> np.ndarray:
    """Hold the size of each sample at the limit and keep its phase."""
    x = np.asarray(signal, dtype=np.complex128)
    return x * np.minimum(1.0, limit / np.maximum(np.abs(x), 1e-300))


def amplify(signal: np.ndarray, model: MemoryPolynomialPA) -> np.ndarray:
    """The polynomial inside its range. Above the input limit the amplifier gives no more output."""
    return memory_polynomial(limit_envelope(signal, model.input_limit), model)


def drifted(model: MemoryPolynomialPA, fraction: float) -> MemoryPolynomialPA:
    """The same amplifier after warming up or aging: stronger distortion, slightly less gain."""
    rows = tuple(tuple(c * (1 - fraction if order == 1 else 1 + fraction) for c in row)
                 for order, row in zip(model.orders, model.coefficients))
    return replace(model, coefficients=rows)


def am_am_am_pm(model: MemoryPolynomialPA, magnitudes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    model.validate()
    r = np.minimum(np.asarray(magnitudes, dtype=float), model.input_limit)
    gain = np.zeros_like(r, dtype=np.complex128)
    for order, taps in zip(model.orders, model.coefficients):
        gain += sum(taps) * r ** (order - 1)
    return r * np.abs(gain), np.angle(gain, deg=True)
