"""Harmonic currents of server power supplies, and the voltage distortion they cause at the supply of a data center."""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass, fields, replace
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

# Current limits in percent of the demand current for orders 2-10, 11-16, 17-22, 23-34, 35-50, and for all together.
CURRENT_LIMITS = ((20.0, (4.0, 2.0, 1.5, 0.6, 0.3), 5.0), (50.0, (7.0, 3.5, 2.5, 1.0, 0.5), 8.0), (100.0, (10.0, 4.5, 4.0, 1.5, 0.7), 12.0),
                  (1000.0, (12.0, 5.5, 5.0, 2.0, 1.0), 15.0), (math.inf, (15.0, 7.0, 6.0, 2.5, 1.4), 20.0))
BAND_ENDS = (10, 16, 22, 34, 50)
VOLTAGE_LIMIT_EACH_PCT, VOLTAGE_LIMIT_TOTAL_PCT = 5.0, 8.0
ORDERS = np.arange(51)
PHASES = np.array([0.0, -2 * np.pi / 3, 2 * np.pi / 3])


@dataclass(frozen=True)
class Scenario:
    voltage_ll_v: float = 480.0
    fundamental_hz: float = 60.0
    cycles: int = 10
    samples_per_cycle: int = 512
    rack_count: int = 24
    rack_load_min_kw: float = 75.0
    rack_load_max_kw: float = 125.0
    power_factor: float = 0.99
    timing_spread_rad: float = 0.05  # racks do not switch at quite the same moment; angle at the supply frequency
    seed: int = 19
    short_circuit_mva: float = 20.0  # strength of the supply at the connection point
    source_x_over_r: float = 5.0
    capacitor_kvar: float = 165.0  # power-factor capacitor at the connection point; 0 for none
    current_harmonics: tuple[tuple[int, float], ...] = ((3, .05), (5, .04), (7, .025), (9, .012), (11, .012), (13, .01), (17, .006), (19, .005), (23, .003), (25, .003))
    source_voltage_harmonics_pct: tuple[tuple[int, float], ...] = ((5, 0.2), (7, 0.15))
    # Resistance and reactance per phase at the supply frequency, from the connection point towards a rack.
    transformer_ohm: tuple[float, float] = (0.0008, 0.0038)
    distribution_ohm: tuple[float, float] = (0.0006, 0.0015)  # one for each of three zones
    busway_ohm: tuple[float, float] = (0.0008, 0.0012)  # likewise
    rack_cable_ohm: tuple[float, float] = (0.002, 0.002)

    def __post_init__(self) -> None:
        for f in fields(self):
            value = getattr(self, f.name)
            if f.name in ("current_harmonics", "source_voltage_harmonics_pct"):
                value = tuple(tuple(x) for x in value)
                object.__setattr__(self, f.name, value)
                if any(len(x) != 2 or not _number(x[0]) or x[0] != int(x[0]) or not 2 <= x[0] <= 50 or not _number(x[1]) or x[1] < 0 for x in value) or len({x[0] for x in value}) != len(value):
                    raise ValueError(f"{f.name} needs each order from 2 to 50 at most once, with a size of at least 0")
            elif f.name.endswith("_ohm"):
                object.__setattr__(self, f.name, tuple(value))
                if len(value) != 2 or not all(_number(x) and x >= 0 for x in value):
                    raise ValueError(f"{f.name} needs a resistance and a reactance of at least 0")
            elif not _number(value) or value < 0 or value == 0 and f.name not in ("timing_spread_rad", "seed", "capacitor_kvar"):
                raise ValueError(f"{f.name} must be a positive number")
            elif f.type == "int" and not isinstance(value, int):
                raise ValueError(f"{f.name} must be a whole number")
        if self.samples_per_cycle < 128:
            raise ValueError("samples_per_cycle must be at least 128 to see order 50")
        if self.rack_load_max_kw < self.rack_load_min_kw or self.power_factor > 1:
            raise ValueError("rack_load_max_kw must not be below rack_load_min_kw, nor power_factor above 1")


def _number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def load(path: str | Path) -> Scenario:
    return Scenario(**json.loads(Path(path).read_text()))


def spectrum(wave: np.ndarray, samples_per_cycle: int) -> np.ndarray:
    """Effective value and angle (relative to a cosine) of orders 0 to 50. The record must hold whole cycles."""
    if wave.shape[-1] % samples_per_cycle or samples_per_cycle < 102:
        raise ValueError("the record must hold whole cycles of at least 102 samples")
    cycles = wave.shape[-1] // samples_per_cycle
    return np.fft.rfft(wave, axis=-1)[..., ORDERS * cycles] * math.sqrt(2) / wave.shape[-1]


def rack_currents(s: Scenario) -> tuple[np.ndarray, np.ndarray]:
    """Load of each rack in kW, and its current per phase, rack and order.

    Each power supply repeats the same wave, a little earlier or later than the others. A shift in time turns a harmonic
    by its order times the angle, which is why high orders partly cancel between racks.
    """
    rng = np.random.default_rng(s.seed)
    loads = rng.uniform(s.rack_load_min_kw, s.rack_load_max_kw, s.rack_count)
    size = loads * 1000 / (math.sqrt(3) * s.voltage_ll_v * s.power_factor)
    shift = PHASES[:, None] - math.acos(s.power_factor) + rng.normal(0, s.timing_spread_rad, (3, s.rack_count))
    angle = 2 * np.pi * np.arange(s.cycles * s.samples_per_cycle) / s.samples_per_cycle + shift[:, :, None]
    shape = np.sin(angle) + sum(share * np.sin(order * angle) for order, share in s.current_harmonics)
    return loads, spectrum(math.sqrt(2) * size[None, :, None] * shape, s.samples_per_cycle)


def impedance(rx: tuple[float, float]) -> np.ndarray:
    """Reactance grows with the order; resistance with its square root, as a simple stand-in for the skin effect."""
    return rx[0] * np.sqrt(ORDERS) + 1j * ORDERS * rx[1]


def source_impedance(s: Scenario) -> tuple[float, float]:
    size = s.voltage_ll_v**2 / (s.short_circuit_mva * 1e6)
    r = size / math.hypot(1, s.source_x_over_r)
    return r, r * s.source_x_over_r


def current_limits(ratio: float) -> tuple[np.ndarray, float]:
    """Limit for each order, and for all together, from short-circuit current over demand current."""
    if not _number(ratio) or ratio <= 0:
        raise ValueError("the ratio of short-circuit to demand current must be positive")
    _, bands, total = next(row for row in CURRENT_LIMITS if ratio < row[0])
    each = np.array([math.inf, math.inf, *(bands[next(k for k, end in enumerate(BAND_ENDS) if h <= end)] * (.5 if h in (2, 4, 6) else 1) for h in range(2, 51))])
    return each, total


def analyze(s: Scenario = Scenario()) -> dict:
    """Currents and voltages at the connection point and below it, for every order."""
    loads, racks = rack_currents(s)
    phase_v = s.voltage_ll_v / math.sqrt(3)
    turn = np.exp(1j * (PHASES[:, None] * ORDERS - np.pi / 2))
    source = np.zeros(51)
    source[1] = phase_v
    for order, pct in s.source_voltage_harmonics_pct:
        source[int(order)] = phase_v * pct / 100
    source = source * turn
    load_i, z = racks.sum(axis=1), impedance(source_impedance(s))[1:]
    capacitor = 1j * ORDERS[1:] * s.capacitor_kvar * 1000 / s.voltage_ll_v**2
    # The source feeds load and capacitor through its impedance. Solve for the voltage where they meet.
    pcc, grid = np.zeros((3, 51), complex), np.zeros((3, 51), complex)
    pcc[:, 1:] = (source[:, 1:] / z - load_i[:, 1:]) / (1 / z + capacitor)
    grid[:, 1:] = (source[:, 1:] - pcc[:, 1:]) / z
    zone = np.arange(s.rack_count) % 3
    zone_i = np.stack([racks[:, zone == k].sum(axis=1) for k in range(3)], axis=1)
    nodes = {"connection point": pcc, "transformer": pcc - load_i * impedance(s.transformer_ohm)}
    for k in range(3):
        nodes[f"distribution {k + 1}"] = nodes["transformer"] - zone_i[:, k] * impedance(s.distribution_ohm)
        nodes[f"busway {k + 1}"] = nodes[f"distribution {k + 1}"] - zone_i[:, k] * impedance(s.busway_ohm)
    for k in range(s.rack_count):
        nodes[f"rack {k + 1}"] = nodes[f"busway {zone[k] + 1}"] - racks[:, k] * impedance(s.rack_cable_ohm)
    demand = float(np.abs(grid[:, 1]).max())
    short_circuit = s.short_circuit_mva * 1e6 / (math.sqrt(3) * s.voltage_ll_v)
    each, total = current_limits(short_circuit / demand)
    i_pct = 100 * np.abs(grid) / demand
    v_pct = {name: 100 * np.abs(v) / np.abs(v[:, 1:2]) for name, v in nodes.items()}
    def together(x: np.ndarray) -> np.ndarray:
        return np.sqrt((x[:, 2:] ** 2).sum(axis=1))
    worst_i, worst_v = i_pct[:, 2:].max(axis=0), v_pct["connection point"][:, 2:].max(axis=0)
    return {"loads_kw": loads, "load_current_a": load_i, "grid_current_a": grid, "neutral_current_a": load_i.sum(axis=0), "voltage_v": nodes, "current_pct": i_pct, "voltage_pct": v_pct,
            "current_limit_pct": each, "current_total_limit_pct": total, "current_total_pct": together(i_pct), "voltage_total_pct": {name: together(v) for name, v in v_pct.items()},
            "demand_current_a": demand, "short_circuit_current_a": short_circuit, "remaining_share": np.abs(load_i).mean(axis=0) / np.maximum(np.abs(racks).sum(axis=1).mean(axis=0), 1e-12),
            "current_ok": bool(np.all(worst_i <= each[2:]) and together(i_pct).max() <= total),
            "voltage_ok": bool(worst_v.max() <= VOLTAGE_LIMIT_EACH_PCT and together(v_pct["connection point"]).max() <= VOLTAGE_LIMIT_TOTAL_PCT),
            "largest_current_order": int(worst_i.argmax()) + 2, "largest_voltage_order": int(worst_v.argmax()) + 2}


def resonance_order(s: Scenario) -> float | None:
    """Order at which capacitor and supply inductance swing together."""
    return math.sqrt(s.voltage_ll_v**2 / (source_impedance(s)[1] * s.capacitor_kvar * 1000)) if s.capacitor_kvar else None


def describe(s: Scenario, r: dict) -> dict:
    point = r["voltage_pct"]["connection point"]
    return {"capacitor_kvar": s.capacitor_kvar, "resonance_order": resonance_order(s), "demand_current_a": r["demand_current_a"], "short_circuit_over_demand": r["short_circuit_current_a"] / r["demand_current_a"],
            "largest_current_order": r["largest_current_order"], "largest_current_pct": float(r["current_pct"][:, 2:].max()), "largest_voltage_order": r["largest_voltage_order"],
            "largest_voltage_pct": float(point[:, 2:].max()), "current_distortion_pct": float(r["current_total_pct"].max()), "current_distortion_limit_pct": r["current_total_limit_pct"],
            "voltage_distortion_pct": float(r["voltage_total_pct"]["connection point"].max()), "voltage_distortion_limit_pct": VOLTAGE_LIMIT_TOTAL_PCT,
            "voltage_distortion_at_worst_rack_pct": float(max(v.max() for name, v in r["voltage_total_pct"].items() if name.startswith("rack"))),
            "neutral_current_a": float(np.sqrt((np.abs(r["neutral_current_a"][1:]) ** 2).sum())), "current_within_limits": r["current_ok"], "voltage_within_limits": r["voltage_ok"]}


def compare(s: Scenario) -> dict[str, tuple[Scenario, dict]]:
    bare = replace(s, capacitor_kvar=0.0)
    return {"without capacitor": (bare, analyze(bare)), "with capacitor": (s, analyze(s))}


def plot(cases: dict[str, tuple[Scenario, dict]], path: Path) -> None:
    orders, (without, with_cap) = ORDERS[2:31], (r for _, r in cases.values())
    fig, ax = plt.subplots(3, 1, figsize=(10, 9), sharex=True, constrained_layout=True)
    ax[0].bar(orders, 100 * np.abs(with_cap["load_current_a"][0, 2:31]) / with_cap["demand_current_a"], color="#176b87")
    ax[0].set(ylabel="Racks (% of demand)", title="Harmonic current the racks draw: a few percent")
    for a, key in ((ax[1], "current_pct"), (ax[2], "voltage_pct")):
        for r, color, name, move in ((without, "#8fb8de", "without capacitor", -.2), (with_cap, "#c65336", "with capacitor", .2)):
            values = r[key] if key == "current_pct" else r[key]["connection point"]
            a.bar(orders + move, values[0, 2:31], .4, color=color, label=name)
            if key == "voltage_pct":
                a.plot(orders, np.round(values[0, 2:31], 6), ".", ms=3, color=color)
    ax[1].step(orders, with_cap["current_limit_pct"][2:31], where="mid", color="k", ls=":", label="limit")
    ax[2].axhline(VOLTAGE_LIMIT_EACH_PCT, color="k", ls=":", label="limit")
    ax[1].set(ylabel="From the supply (% of demand)", title="Current from the supply")
    ax[2].set(ylabel="Voltage (% of 60 Hz)", xlabel="Harmonic order", title="Voltage disturbance at the connection point")
    for a in ax:
        a.grid(alpha=.3)
    ax[1].legend()
    ax[2].legend()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def write_results(out: Path, cases: dict[str, tuple[Scenario, dict]]) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    with (out / "harmonics.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["case", "phase", "order", "rack_current_a", "supply_current_a", "supply_current_pct", "current_limit_pct", "voltage_pct", "voltage_limit_pct"])
        for name, (_, r) in cases.items():
            for p, phase in enumerate("ABC"):
                for h in range(2, 51):
                    w.writerow([name, phase, h, *(f"{x:.5g}" for x in (abs(r["load_current_a"][p, h]), abs(r["grid_current_a"][p, h]), r["current_pct"][p, h], r["current_limit_pct"][h],
                                                                       r["voltage_pct"]["connection point"][p, h], VOLTAGE_LIMIT_EACH_PCT))])
    summary = {"claim_boundary": "One synthetic snapshot compared with limits modelled on IEEE 519-2022; not a compliance assessment.", "scenario": asdict(next(reversed(cases.values()))[0]),
               "cases": {name: describe(s, r) for name, (s, r) in cases.items()}}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    plot(cases, out / "pcc_harmonics.png")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Harmonics at the supply of a data center, with and without a power-factor capacitor.")
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("examples") / "demo.json")
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args()
    try:
        cases = compare(load(args.config))
    except (OSError, ValueError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(write_results(args.out, cases)["cases"], indent=2))


if __name__ == "__main__":
    main()
