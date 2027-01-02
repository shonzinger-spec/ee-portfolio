"""Invented fleet and prices for the example."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .model import Config, Fleet


def synthetic_fleet(count: int = 1000, hours: int = 24, seed: int = 174) -> Fleet:
    if isinstance(count, bool) or not isinstance(count, int) or count < 1 or hours < 12:
        raise ValueError("the example fleet needs at least one car and 12 hours")
    rng = np.random.default_rng(seed)
    capacity = rng.uniform(50, 75, count)
    arrival = rng.integers(0, hours - 8, count)
    departure = np.minimum(hours, arrival + rng.integers(7, 11, count))
    initial, target = rng.uniform(.25, .55, count), rng.uniform(.72, .84, count)
    return Fleet(capacity, initial, target, arrival, departure, np.full(count, 7.2), np.full(count, 5.0), np.full(count, 48.0))


def synthetic_prices() -> np.ndarray:
    """$ per kWh for each hour: cheap at night, dearest in the evening."""
    return np.array([.045, .042, .040, .038, .040, .050, .070, .085, .090, .082, .074, .068, .064, .060, .058, .062, .075, .095, .120, .135, .110, .085, .065, .052])


def load(path: str | Path) -> tuple[np.ndarray, Fleet, Config]:
    raw = json.loads(Path(path).read_text())
    count, seed, prices = raw.pop("vehicle_count", 1000), raw.pop("seed", 174), np.asarray(raw.pop("prices_per_kwh", synthetic_prices()), dtype=float)
    c = Config(**raw)
    return prices, synthetic_fleet(count, round(len(prices) * c.dt_hours), seed), c
