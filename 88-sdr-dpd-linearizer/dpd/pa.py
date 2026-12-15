from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np


@dataclass(frozen=True)
class MemoryPolynomialPA:
    orders: tuple[int, ...]
    coefficients: tuple[tuple[complex, ...], ...]
    name: str = "illustrative-memory-polynomial"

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
                delayed = np.concatenate((np.zeros(delay, dtype=np.complex128), nonlinear[:-delay]))
            y += coefficient * delayed
    return y


def am_am_am_pm(model: MemoryPolynomialPA, magnitudes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    model.validate()
    r = np.asarray(magnitudes, dtype=float)
    gain = np.zeros_like(r, dtype=np.complex128)
    for order, taps in zip(model.orders, model.coefficients):
        gain += sum(taps) * r ** (order - 1)
    return r * np.abs(gain), np.angle(gain, deg=True)
