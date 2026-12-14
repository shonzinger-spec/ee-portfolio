"""24-hour synthetic profiles for load, solar PV and wind (all deterministic).

All profiles are length-24 hourly arrays on the frozen snapshot index
(hours 0..23).  Equations (documented design shapes, not measured data):

  load_shape[h] = L[h] / max(L)          with L the frozen 24-value design
      table in config (overnight trough ~0.47, morning shoulder ~0.74,
      evening peak 1.00 at hour 20).  No noise: the load shape is identical
      at every bus so scenario numbers stay directly comparable with the
      published 100 % load base case.

  solar[h] = clip(sin(pi * (h - 6) / 14), 0, None) ** 1.5
             * (1 - 0.15 * cloud[h]) * (1 + jitter_bus)
      clear-sky-ish bell between sunrise 06:00 and sunset 20:00 (14 daylight
      hours), exactly 0 at night; cloud[] is a smooth seeded interpolation of
      5 uniform knots in [0, 1]; jitter_bus is a fixed per-site factor.

  wind[h] = clip(0.30 + 0.25 * sin(2 * pi * (h - 21) / 24)
                 + 0.08 * (2 * smooth[h] - 1), 0.05, 0.95) * (1 + jitter_bus)
      mixed regime with a night peak at hour 03 and an afternoon trough at
      hour 15, floor 0.05, smooth seeded noise, fixed per-site factor.

Determinism: numpy.random.RandomState (frozen legacy generator) only; the
same seed reproduces the same arrays bit-for-bit.  Seeds live in config and
must stay outside the forbidden 8090-8099 design block.
"""

from __future__ import annotations

import numpy as np

from feeder33 import config

SNAPSHOTS = tuple(range(config.N_HOURS))
SUNRISE_H, SUNSET_H = 6, 20         # 14 daylight hours
WIND_FLOOR, WIND_CEIL = 0.05, 0.95

# Frozen load design table (one value per hour, before normalization).
_LOAD_DESIGN: tuple[float, ...] = (
    0.52, 0.50, 0.48, 0.47, 0.48, 0.52, 0.60, 0.68, 0.74, 0.72, 0.70, 0.68,
    0.66, 0.65, 0.66, 0.68, 0.74, 0.82, 0.90, 0.96, 1.00, 0.97, 0.86, 0.66,
)


class ProfileError(ValueError):
    """Raised when a generated or supplied profile is invalid."""


def _smooth_noise(seed: int, knots: int = 5) -> np.ndarray:
    """Smooth piecewise-linear noise in [0, 1] from seeded uniform knots."""
    rs = np.random.RandomState(seed)
    xs = np.linspace(0.0, config.N_HOURS - 1, knots)
    ys = rs.uniform(0.0, 1.0, size=knots)
    return np.interp(np.arange(config.N_HOURS, dtype=float), xs, ys)


def load_shape() -> np.ndarray:
    """Normalized 24 h load shape; max is exactly 1.0 (hour 20)."""
    arr = np.asarray(_LOAD_DESIGN, dtype=float)
    if arr.shape != (config.N_HOURS,):
        raise ProfileError("load design table must have 24 entries")
    if not np.all(np.isfinite(arr)) or np.any(arr <= 0.0):
        raise ProfileError("load design table must be finite and positive")
    return arr / arr.max()


def solar_cf(seed: int | None = None, site_jitter: dict[str, float] | None = None
             ) -> dict[str, np.ndarray]:
    """Per-site solar capacity-factor profiles (0 at night, bell by day).

    Mutant ``pv_flattened`` (negative gate) flattens every site to a constant
    0.45 so the night-zero and bell checks must fail.
    """
    seed = config.SEED_SOLAR if seed is None else seed
    cloud = _smooth_noise(seed)
    hours = np.arange(config.N_HOURS, dtype=float)
    bell = np.clip(np.sin(np.pi * (hours - SUNRISE_H) / (SUNSET_H - SUNRISE_H)),
                   0.0, None) ** 1.5
    if config.MUTANT == "pv_flattened":
        base = np.full(config.N_HOURS, 0.45)
    else:
        base = bell * (1.0 - 0.15 * cloud)
        base[(hours < SUNRISE_H) | (hours >= SUNSET_H)] = 0.0
    jitter = site_jitter or {}
    out = {}
    for bus in config.PV_UNITS:
        fac = jitter.get(bus, 1.0)
        out[bus] = np.clip(base * fac, 0.0, 1.0)
    return out


def wind_cf(seed: int | None = None, site_jitter: dict[str, float] | None = None
            ) -> dict[str, np.ndarray]:
    """Per-site wind capacity-factor profiles (night-peaked mixed regime)."""
    seed = config.SEED_WIND if seed is None else seed
    smooth = _smooth_noise(seed)
    hours = np.arange(config.N_HOURS, dtype=float)
    base = 0.30 + 0.25 * np.sin(2.0 * np.pi * (hours - 21.0) / 24.0)
    base = np.clip(base + 0.08 * (2.0 * smooth - 1.0), WIND_FLOOR, WIND_CEIL)
    if config.MUTANT == "pv_flattened":
        base = np.full(config.N_HOURS, 0.45)  # same flattening for comparability
    jitter = site_jitter or {}
    out = {}
    for bus in config.WIND_UNITS:
        fac = jitter.get(bus, 1.0)
        # Clip after the site factor so the documented floor holds exactly.
        out[bus] = np.clip(base * fac, WIND_FLOOR, 1.0)
    return out


def site_jitter(seed_base: int, buses: list[str], amp: float) -> dict[str, float]:
    """Fixed per-site multiplicative factors in [1 - amp, 1 + amp]."""
    rs = np.random.RandomState(seed_base)
    return {bus: float(1.0 + amp * rs.uniform(-1.0, 1.0)) for bus in buses}


def build_profiles() -> dict[str, object]:
    """Build and validate every profile; returns a plain dict of arrays.

    Keys: 'load' (24,), 'solar' {bus: (24,)}, 'wind' {bus: (24,)},
    'snapshots' (24,).  Raises ProfileError on any invalid entry.
    """
    solar_jitter = site_jitter(config.SEED_SOLAR + 1, list(config.PV_UNITS), 0.05)
    wind_jitter = site_jitter(config.SEED_WIND + 1, list(config.WIND_UNITS), 0.07)
    profiles = {
        "load": load_shape(),
        "solar": solar_cf(site_jitter=solar_jitter),
        "wind": wind_cf(site_jitter=wind_jitter),
        "snapshots": np.arange(config.N_HOURS, dtype=int),
    }
    validate_profiles(profiles)
    return profiles


def validate_profiles(profiles: dict[str, object]) -> None:
    """Raise ProfileError unless every profile is finite, in range and shaped.

    Checks: length 24, float, all finite, no NaN; load in (0, 1] with max 1.0;
    solar in [0, 1] with exactly-zero night hours; wind in [0.05 floor, 1].
    A NaN injected anywhere (the brief's edge case) is rejected here.
    """
    n = config.N_HOURS
    load = np.asarray(profiles["load"], dtype=float)
    if load.shape != (n,):
        raise ProfileError(f"load profile must be length {n}, got {load.shape}")
    if not np.all(np.isfinite(load)):
        raise ProfileError("load profile contains NaN/Inf")
    if np.any(load <= 0.0) or np.any(load > 1.0):
        raise ProfileError("load profile must lie in (0, 1]")
    if abs(load.max() - 1.0) > 1e-12:
        raise ProfileError("load profile must be normalized to peak 1.0")
    for key, expected_buses in (("solar", config.PV_UNITS), ("wind", config.WIND_UNITS)):
        per_site = profiles[key]
        if set(per_site) != set(expected_buses):
            raise ProfileError(f"{key} profiles missing sites {set(expected_buses)}")
        for bus, arr in per_site.items():
            arr = np.asarray(arr, dtype=float)
            if arr.shape != (n,):
                raise ProfileError(f"{key}[{bus}] must be length {n}")
            if not np.all(np.isfinite(arr)):
                raise ProfileError(f"{key}[{bus}] contains NaN/Inf")
            if np.any(arr < 0.0) or np.any(arr > 1.0):
                raise ProfileError(f"{key}[{bus}] outside [0, 1]")
            if key == "solar" and np.any(arr[:SUNRISE_H] != 0.0) \
                    or (key == "solar" and np.any(arr[SUNSET_H:] != 0.0)):
                raise ProfileError(f"solar[{bus}] must be exactly zero at night")
            if key == "wind" and np.any(arr < WIND_FLOOR - 1e-12):
                raise ProfileError(f"wind[{bus}] below the documented floor")
    snaps = np.asarray(profiles["snapshots"])
    if snaps.shape != (n,) or not np.array_equal(snaps, np.arange(n)):
        raise ProfileError("snapshots must be 0..23")
