"""Robust loop shaping for an actuator with two lightly damped resonances and uncertain parameters."""

from __future__ import annotations

from dataclasses import dataclass, fields
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import differential_evolution
from scipy.signal import StateSpace, lsim, tf2ss

CROSSOVER_RANGE = (0.65, 1.5)  # allowed crossover as a multiple of the target, over all plants
SPREAD = {"gain": 0.1, "mode1_rad_s": 0.1, "mode2_rad_s": 0.1, "damping1": 0.2, "damping2": 0.2}


@dataclass(frozen=True)
class PlantCase:
    name: str
    gain: float
    mode1_rad_s: float
    mode2_rad_s: float
    damping1: float
    damping2: float

    def __post_init__(self) -> None:
        for item in fields(self)[1:]:
            value = getattr(self, item.name)
            if not math.isfinite(value) or value <= 0 or item.name.startswith("damping") and value >= 1:
                raise ValueError(f"plant {item.name} must be finite and positive, and damping below one")


@dataclass(frozen=True)
class DesignConfig:
    target_bandwidth_rad_s: float = 4.0
    phase_margin_min_deg: float = 45.0
    gain_margin_min_db: float = 6.0
    sensitivity_peak_max: float = 2.0
    frequency_min_rad_s: float = .02
    frequency_max_rad_s: float = 2000.0
    frequency_points: int = 250
    max_iterations: int = 200
    random_seed: int = 144

    def __post_init__(self) -> None:
        for item in fields(self):
            value = getattr(self, item.name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{item.name} must be a finite number")
        if min(self.target_bandwidth_rad_s, self.phase_margin_min_deg) <= 0 or self.gain_margin_min_db < 0 or self.sensitivity_peak_max <= 1:
            raise ValueError("invalid bandwidth, margin, or sensitivity target")
        if not 0 < self.frequency_min_rad_s < self.target_bandwidth_rad_s / 5 or self.frequency_max_rad_s < 20 * self.target_bandwidth_rad_s:
            raise ValueError("the frequency range must reach well below and above the target bandwidth")
        if self.frequency_points < 100 or self.max_iterations < 1:
            raise ValueError("frequency grid and optimizer iteration count are too small")


@dataclass(frozen=True)
class Controller:
    """C(s) = gain (s + zero) / (s (s + pole))"""
    gain: float
    zero_rad_s: float
    pole_rad_s: float

    def __post_init__(self) -> None:
        if not all(math.isfinite(v) and v > 0 for v in (self.gain, self.zero_rad_s, self.pole_rad_s)):
            raise ValueError("controller parameters must be positive")


def uncertain_cases(base: dict[str, float]) -> list[PlantCase]:
    """The nominal plant and all 32 combinations of the lowest and highest value of its five parameters."""
    if set(base) != set(SPREAD):
        raise ValueError(f"plant needs exactly: {', '.join(SPREAD)}")
    cases = [PlantCase("nominal", **base)]
    for i in range(2 ** len(SPREAD)):
        signs = [1 if i >> k & 1 else -1 for k in range(len(SPREAD))]
        cases.append(PlantCase("".join("+" if s > 0 else "-" for s in signs),
                               **{name: base[name] * (1 + s * SPREAD[name]) for name, s in zip(SPREAD, signs)}))
    return cases


def random_cases(base: dict[str, float], count: int, seed: int) -> list[PlantCase]:
    """Plants anywhere inside the same ranges."""
    rng = np.random.default_rng(seed)
    return [PlantCase(f"random {i + 1}", **{name: base[name] * (1 + rng.uniform(-spread, spread)) for name, spread in SPREAD.items()})
            for i in range(count)]


def plant_polynomials(case: PlantCase) -> tuple[np.ndarray, np.ndarray]:
    w1, w2 = case.mode1_rad_s, case.mode2_rad_s
    return np.array([case.gain * w1**2 * w2**2]), np.polymul([1, 2 * case.damping1 * w1, w1**2], [1, 2 * case.damping2 * w2, w2**2])


def controller_polynomials(c: Controller) -> tuple[np.ndarray, np.ndarray]:
    return c.gain * np.array([1, c.zero_rad_s]), np.array([1, c.pole_rad_s, 0])


def plant_frequency(case: PlantCase, s: np.ndarray) -> np.ndarray:
    num, den = plant_polynomials(case)
    return np.polyval(num, s) / np.polyval(den, s)


def controller_frequency(c: Controller, s: np.ndarray) -> np.ndarray:
    return c.gain * (s + c.zero_rad_s) / (s * (s + c.pole_rad_s))


def closed_loop_poles(case: PlantCase, c: Controller) -> np.ndarray:
    (pn, pd), (cn, cd) = plant_polynomials(case), controller_polynomials(c)
    return np.roots(np.polyadd(np.polymul(pd, cd), np.polymul(pn, cn)))


def frequency_grid(case: PlantCase, cfg: DesignConfig) -> np.ndarray:
    """Even steps on a logarithmic scale, with many more around each resonance, whose peak is narrow."""
    near = [w * (1 + d * np.sinh(np.linspace(-4, 4, 81)) / np.sinh(4) * 8)
            for w, d in ((case.mode1_rad_s, case.damping1), (case.mode2_rad_s, case.damping2))]
    w = np.concatenate([np.geomspace(cfg.frequency_min_rad_s, cfg.frequency_max_rad_s, cfg.frequency_points), *near])
    return np.unique(w[(w >= cfg.frequency_min_rad_s) & (w <= cfg.frequency_max_rad_s)])


def weights(cfg: DesignConfig, s: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Limits written as weights: with all weighted values below one, |S| < 1/Ws, |T| < 1/Wt and |C S| < 1/Wu."""
    slow, target = CROSSOVER_RANGE[0] * cfg.target_bandwidth_rad_s, cfg.target_bandwidth_rad_s
    ws = np.abs((s / cfg.sensitivity_peak_max + slow) / (s + .001 * slow))
    wt = np.abs((s / (5 * target) + 1) / (s / (50 * target) + 1))
    return ws, wt, .03


def crossings(w: np.ndarray, loop: np.ndarray) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """(frequency, phase margin in degrees) where |L| = 1, and (frequency, gain margin in dB) where L is real and negative."""
    log_size, unity, real = np.log(np.abs(loop)), [], []
    for i in np.flatnonzero((log_size[:-1] > 0) != (log_size[1:] > 0)):
        share = log_size[i] / (log_size[i] - log_size[i + 1])
        value = loop[i] * (loop[i + 1] / loop[i]) ** share
        unity.append((float(w[i] * (w[i + 1] / w[i]) ** share), float(np.degrees(np.angle(-value)))))
    for i in np.flatnonzero((loop.imag[:-1] > 0) != (loop.imag[1:] > 0)):
        share = loop.imag[i] / (loop.imag[i] - loop.imag[i + 1])
        value = loop.real[i] + share * (loop.real[i + 1] - loop.real[i])
        if value < 0:
            real.append((float(w[i] * (w[i + 1] / w[i]) ** share), float(-20 * np.log10(-value))))
    return unity, real


def case_metrics(case: PlantCase, c: Controller, cfg: DesignConfig, grid: np.ndarray | None = None,
                 plant: np.ndarray | None = None) -> dict[str, Any]:
    w = frequency_grid(case, cfg) if grid is None else grid
    s = 1j * w
    control = controller_frequency(c, s)
    loop = (plant_frequency(case, s) if plant is None else plant) * control
    unity, real = crossings(w, loop)
    sensitivity = 1 / (1 + loop)
    ws, wt, wu = weights(cfg, s)
    poles = closed_loop_poles(case, c)
    return {
        "case": case.name, "stable": bool(np.max(poles.real) < -1e-7), "closed_loop_poles": poles,
        # A negative margin belongs to a loop that is already past the limit.
        "phase_margin_deg": min((m for _, m in unity), default=180.0), "gain_margin_db": min((m for _, m in real), default=80.0),
        "sensitivity_peak": float(np.max(np.abs(sensitivity))),
        "weighted_sensitivity": float(np.max(ws * np.abs(sensitivity))),
        "weighted_complementary": float(np.max(wt * np.abs(loop * sensitivity))),
        "weighted_control": float(np.max(wu * np.abs(control * sensitivity))),
        "crossover_rad_s": min((f for f, _ in unity), default=0.0),
        "last_crossover_rad_s": max((f for f, _ in unity), default=0.0),
    }


def worst(metrics: list[dict[str, Any]]) -> dict[str, float]:
    return {
        "phase_margin_deg": min(m["phase_margin_deg"] for m in metrics),
        "gain_margin_db": min(m["gain_margin_db"] for m in metrics),
        "sensitivity_peak": max(m["sensitivity_peak"] for m in metrics),
        "crossover_min_rad_s": min(m["crossover_rad_s"] for m in metrics),
        "crossover_max_rad_s": max(m["last_crossover_rad_s"] for m in metrics),
        "weighted_norm": max(max(m["weighted_sensitivity"], m["weighted_complementary"], m["weighted_control"]) for m in metrics),
    }


def shortfalls(w: dict[str, float], cfg: DesignConfig) -> dict[str, float]:
    """How far each requirement is missed, relative to its size. Empty when all are met."""
    low, high = (share * cfg.target_bandwidth_rad_s for share in CROSSOVER_RANGE)
    missed = {
        "phase margin": (cfg.phase_margin_min_deg - w["phase_margin_deg"]) / cfg.phase_margin_min_deg,
        "gain margin": (cfg.gain_margin_min_db - w["gain_margin_db"]) / max(cfg.gain_margin_min_db, 1),
        "sensitivity peak": (w["sensitivity_peak"] - cfg.sensitivity_peak_max) / cfg.sensitivity_peak_max,
        "speed": (low - w["crossover_min_rad_s"]) / low,
        "crossover too high": (w["crossover_max_rad_s"] - high) / high,
    }
    return {name: value for name, value in missed.items() if value > 0}


def design_controller(base_plant: dict[str, float], cfg: DesignConfig) -> dict[str, Any]:
    cases = uncertain_cases(base_plant)
    grids = [frequency_grid(c, cfg) for c in cases]
    plants = [plant_frequency(c, 1j * w) for c, w in zip(cases, grids)]
    target = cfg.target_bandwidth_rad_s
    # Searched on a logarithmic scale: slope at low frequency (which sets the speed), zero and pole.
    limits = {"speed": (.3 * target, 3 * target), "zero": (.05 * target, 100 * max(target, base_plant["mode2_rad_s"])),
              "pole": (.05 * target, 100 * max(target, base_plant["mode2_rad_s"]))}

    def controller(x: np.ndarray) -> Controller:
        speed, zero, pole = 10.0 ** np.asarray(x)
        return Controller(float(speed * pole / zero), float(zero), float(pole))

    def evaluate(x: np.ndarray) -> float:
        c = controller(x)
        growth = max(float(np.max(closed_loop_poles(case, c).real)) for case in cases)
        if growth >= -1e-7:
            return 1e3 * (1 + growth / target)
        w = worst([case_metrics(case, c, cfg, grid, plant) for case, grid, plant in zip(cases, grids, plants)])
        return w["weighted_norm"] + 20 * sum(shortfalls(w, cfg).values())

    bounds = [tuple(np.log10(v)) for v in limits.values()]
    result = differential_evolution(evaluate, bounds, seed=cfg.random_seed, maxiter=cfg.max_iterations, popsize=8, tol=1e-4, polish=False)
    chosen = controller(result.x)
    metrics = [case_metrics(case, chosen, cfg, grid, plant) for case, grid, plant in zip(cases, grids, plants)]
    summary = worst(metrics)
    stable = all(m["stable"] for m in metrics)
    missed = ([] if stable else ["stability"]) + list(shortfalls(summary, cfg))
    return {"controller": chosen, "cases": cases, "metrics": metrics, "worst": summary, "missed": missed,
            "constraints_met": not missed, "weights_met": summary["weighted_norm"] <= 1,
            "at_search_limit": [name for name, x, (low, high) in zip(limits, result.x, bounds) if min(x - low, high - x) < .01 * (high - low)],
            "optimizer_success": bool(result.success), "optimizer_message": str(result.message)}


def check_random_plants(base: dict[str, float], c: Controller, cfg: DesignConfig, count: int = 500) -> dict[str, Any]:
    """Judge the finished design on plants that the search has not seen."""
    metrics = [case_metrics(case, c, cfg) for case in random_cases(base, count, cfg.random_seed)]
    summary = worst(metrics)
    return {"plants": count, "unstable": sum(not m["stable"] for m in metrics), "missed": list(shortfalls(summary, cfg)), **summary}


def step_response(case: PlantCase, c: Controller, duration_s: float, samples: int = 2001) -> tuple[np.ndarray, np.ndarray]:
    (pn, pd), (cn, cd) = plant_polynomials(case), controller_polynomials(c)
    num = np.polymul(pn, cn)
    t = np.linspace(0, duration_s, samples)
    _, y, _ = lsim(StateSpace(*tf2ss(num, np.polyadd(np.polymul(pd, cd), num))), np.ones(samples), t)
    return t, y


def settling_time(t: np.ndarray, y: np.ndarray, band: float = .02) -> float | None:
    """Time after which the response stays within the band around one; None if it never does."""
    outside = np.flatnonzero(np.abs(y - 1) > band)
    if not len(outside):
        return 0.0
    return float(t[outside[-1] + 1]) if outside[-1] + 1 < len(t) else None


def load_scenario(path: str | Path) -> tuple[str, dict[str, float], DesignConfig]:
    data = json.loads(Path(path).read_text())
    return str(data["name"]), {k: float(v) for k, v in data["plant"].items()}, DesignConfig(**data.get("design", {}))
