from __future__ import annotations

import cmath
import math


def fft_radix2(values: list[complex]) -> list[complex]:
    """Iterative forward Cooley-Tukey FFT; unnormalized, sign convention exp(-j2πkn/N)."""
    n = len(values)
    if n == 0 or n & (n - 1):
        raise ValueError("FFT length must be a positive power of two")
    out = list(values)
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            out[i], out[j] = out[j], out[i]
    length = 2
    while length <= n:
        root = cmath.exp(-2j * math.pi / length)
        half = length // 2
        for start in range(0, n, length):
            twiddle = 1 + 0j
            for offset in range(half):
                even = out[start + offset]
                odd = twiddle * out[start + offset + half]
                out[start + offset] = even + odd
                out[start + offset + half] = even - odd
                twiddle *= root
        length *= 2
    return out
