from __future__ import annotations

import math


def complete_elliptic_k(modulus: float, tolerance: float = 1e-15) -> float:
    """Complete elliptic integral K(k) via the arithmetic-geometric mean."""
    if not math.isfinite(modulus) or not 0.0 <= modulus <= 1.0:
        raise ValueError("elliptic modulus must be finite and within [0, 1]")
    if modulus == 1.0:
        return math.inf
    a = 1.0
    b = math.sqrt(max(0.0, 1.0 - modulus * modulus))
    for _ in range(100):
        next_a = (a + b) / 2.0
        next_b = math.sqrt(a * b)
        a, b = next_a, next_b
        if abs(a - b) <= tolerance * a:
            return math.pi / (2.0 * a)
    raise ArithmeticError("AGM elliptic integral failed to converge")


def elliptic_ratio(modulus: float) -> float:
    """Return K(k)/K(k'), where k' = sqrt(1-k²)."""
    complementary = math.sqrt(max(0.0, 1.0 - modulus * modulus))
    return complete_elliptic_k(modulus) / complete_elliptic_k(complementary)
