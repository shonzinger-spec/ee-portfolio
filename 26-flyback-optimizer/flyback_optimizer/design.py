"""First-order flyback magnetics screening with explicit assumptions."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import csv
import json
import math
from pathlib import Path
from typing import Any

MU0 = 4 * math.pi * 1e-7
COPPER_RESISTIVITY = 1.724e-8  # ohm metre at 20 C
COPPER_TEMP_COEFF = 0.00393


@dataclass(frozen=True)
class DesignSpec:
    frequency_hz: float
    primary_inductance_h: float
    current_limit_a: float  # the controller's cycle-by-cycle limit; the core must not saturate at it
    input_voltage_v: float
    maximum_duty: float
    output_power_w: float
    max_flux_density_t: float
    max_temperature_c: float
    ambient_c: float = 25.0
    window_fill_limit: float = 0.35  # bare copper of both windings over window area
    max_candidates: int = 100000

    def __post_init__(self) -> None:
        for name, value in asdict(self).items():
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be positive and finite")
        if self.maximum_duty >= 1:
            raise ValueError("maximum_duty must be below 1")
        if self.window_fill_limit >= 1:
            raise ValueError("window_fill_limit must be below 1")
        if self.max_temperature_c <= self.ambient_c:
            raise ValueError("max_temperature_c must be above ambient_c")

    @classmethod
    def from_json(cls, path: str | Path) -> "DesignSpec":
        return cls(**json.loads(Path(path).read_text()))


def read_csv(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError(f"no rows in {path}")
    return rows


def _number(row: dict[str, str], key: str) -> float:
    value = float(row[key])
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{key} must be positive and finite")
    return value


def copper_resistivity(temperature_c: float) -> float:
    return COPPER_RESISTIVITY * (1 + COPPER_TEMP_COEFF * (temperature_c - 20))


def skin_depth_m(frequency_hz: float, temperature_c: float) -> float:
    return math.sqrt(copper_resistivity(temperature_c) / (math.pi * frequency_hz * MU0))


def ac_resistance_factor(wire_diameter_m: float, skin_depth: float, layers: int, pitch_m: float) -> float:
    """Dowell's AC to DC resistance ratio for full layers of round wire."""
    h = (math.pi / 4) ** 0.75 * wire_diameter_m / skin_depth * math.sqrt(wire_diameter_m / pitch_m)
    skin = (math.sinh(2 * h) + math.sin(2 * h)) / (math.cosh(2 * h) - math.cos(2 * h))
    proximity = (math.sinh(h) - math.sin(h)) / (math.cosh(h) + math.cos(h))
    return h * (skin + 2 * (layers**2 - 1) / 3 * proximity)


@dataclass(frozen=True)
class Operation:
    """Primary and secondary current, both referred to the primary."""
    duty: float
    second_interval: float  # part of the period during which the secondary conducts
    ripple_a: float
    peak_a: float

    @property
    def valley_a(self) -> float:
        return self.peak_a - self.ripple_a

    def rms(self, fraction: float) -> float:
        a, b = self.valley_a, self.peak_a
        return math.sqrt(fraction * (a * a + a * b + b * b) / 3)

    def mean(self, fraction: float) -> float:
        return fraction * (self.valley_a + self.peak_a) / 2


def operating_point(spec: DesignSpec, input_power_w: float) -> Operation:
    """Currents that carry the power at the lowest input voltage.

    The turns ratio is assumed to be chosen so that the converter reaches
    maximum_duty when the current never falls to zero. At lower power the
    current does fall to zero and the duty shortens.
    """
    period = 1.0 / spec.frequency_hz
    full_ripple = spec.input_voltage_v * spec.maximum_duty * period / spec.primary_inductance_h
    middle = input_power_w / (spec.input_voltage_v * spec.maximum_duty)
    if middle >= full_ripple / 2:
        return Operation(spec.maximum_duty, 1 - spec.maximum_duty, full_ripple, middle + full_ripple / 2)
    peak = math.sqrt(2 * input_power_w / (spec.primary_inductance_h * spec.frequency_hz))
    duty = peak * spec.primary_inductance_h * spec.frequency_hz / spec.input_voltage_v
    return Operation(duty, duty * (1 - spec.maximum_duty) / spec.maximum_duty, peak, peak)


def air_gap_m(turns: int, inductance_h: float, area_m2: float, path_m: float, permeability: float) -> float | None:
    """Gap that gives the inductance, or None if no gap does.

    Field spreading is included by widening each side of a square center leg by
    the gap. Beyond a gap as wide as the leg the estimate has no solution.
    """
    needed = turns**2 * MU0 / inductance_h - path_m / (permeability * area_m2)  # gap / effective area
    if needed <= 0:
        return None
    side = math.sqrt(area_m2)
    # needed = g / (side + g)^2; take the smaller root.
    b = 1 / needed - 2 * side
    root = b * b - 4 * area_m2
    if b <= 0 or root < 0:
        return None
    return (b - math.sqrt(root)) / 2


def _evaluate(spec: DesignSpec, core: dict[str, str], material: dict[str, str], wire: dict[str, str],
              turns: int) -> tuple[str, dict[str, Any] | None]:
    """Return the first limit that this candidate breaks, or "feasible" with its results."""
    ae = _number(core, "Ae_mm2") * 1e-6
    aw = _number(core, "Aw_mm2") * 1e-6
    width = _number(core, "winding_width_mm") * 1e-3
    le = _number(core, "le_mm") * 1e-3
    diameter = _number(wire, "bare_diameter_mm") * 1e-3
    pitch = _number(wire, "insulated_diameter_mm") * 1e-3
    if pitch < diameter:
        raise ValueError("insulated wire diameter must not be below the bare diameter")
    volume = ae * le
    # Saturation is checked at the current limit, which an overload reaches.
    limit_flux = spec.primary_inductance_h * spec.current_limit_a / (turns * ae)
    if limit_flux >= min(spec.max_flux_density_t, _number(material, "Bsat_T")):
        return "saturation", None
    gap = air_gap_m(turns, spec.primary_inductance_h, ae, le, _number(material, "relative_permeability"))
    if gap is None or gap > _number(core, "max_gap_mm") * 1e-3:
        return "air gap", None
    copper_area = math.pi * diameter**2 / 4
    # The secondary is assumed to use the same copper cross-section and the same number of layers.
    fill = 2 * turns * copper_area / aw
    per_layer = int(width / pitch + 1e-9)
    if per_layer < 1:
        return "window", None
    layers = math.ceil(turns / per_layer)
    if fill > spec.window_fill_limit or 2 * layers * pitch * width > aw or layers > int(core["max_layers"]):
        return "window", None
    dc_resistance = copper_resistivity(spec.max_temperature_c) * turns * _number(core, "MLT_mm") * 1e-3 / copper_area
    skin = skin_depth_m(spec.frequency_hz, spec.max_temperature_c)
    ac_factor = ac_resistance_factor(diameter, skin, layers, pitch)
    loss = 0.0
    for _ in range(100):
        point = operating_point(spec, spec.output_power_w + loss)
        copper_loss = 0.0
        for fraction in (point.duty, point.second_interval):
            rms, mean = point.rms(fraction), point.mean(fraction)
            copper_loss += dc_resistance * (mean**2 + ac_factor * (rms**2 - mean**2))
        # Only the changing part of the flux heats the core: half the swing, not the peak.
        swing = spec.primary_inductance_h * point.ripple_a / (turns * ae) / 2
        core_loss = (_number(material, "steinmetz_k") * spec.frequency_hz ** _number(material, "steinmetz_alpha")
                     * swing ** _number(material, "steinmetz_beta")) * volume
        previous, loss = loss, copper_loss + core_loss
        if loss > spec.output_power_w:
            return "temperature", None
        if abs(loss - previous) < 1e-9:
            break
    if point.peak_a > spec.current_limit_a:
        return "current limit", None
    rise = loss * _number(core, "thermal_resistance_k_w")
    if spec.ambient_c + rise > spec.max_temperature_c:
        return "temperature", None
    return "feasible", {
        "core_id": core["core_id"], "material_id": material["material_id"], "wire_id": wire["wire_id"],
        "turns": turns, "layers": layers, "window_fill_fraction": fill, "gap_mm": gap * 1e3,
        "duty": point.duty, "peak_current_a": point.peak_a, "ripple_current_a": point.ripple_a,
        "flux_density_at_limit_t": limit_flux, "flux_swing_amplitude_t": swing,
        "skin_depth_mm": skin * 1e3, "ac_resistance_factor": ac_factor,
        "copper_loss_w": copper_loss, "core_loss_w": core_loss, "total_loss_w": loss,
        "estimated_temperature_rise_c": rise, "estimated_temperature_c": spec.ambient_c + rise,
        "magnetics_efficiency_fraction": spec.output_power_w / (spec.output_power_w + loss),
        "core_mass_kg": volume * _number(material, "density_kg_m3"),
    }


def optimize(spec: DesignSpec, cores: list[dict[str, str]], materials: list[dict[str, str]],
             base: str | Path = ".") -> dict[str, Any]:
    """Try every core, wire and turn count. Wire-table paths are relative to base."""
    material_by_id = {row["material_id"]: row for row in materials}
    results: list[dict[str, Any]] = []
    rejected = dict.fromkeys(("saturation", "air gap", "window", "current limit", "temperature"), 0)
    examined = 0
    for core in cores:
        material = material_by_id.get(core["material_id"])
        if material is None:
            raise ValueError(f"core {core.get('core_id')} references missing material")
        for wire in read_csv(Path(base) / core["wire_table"]):
            for turns in range(1, int(core["max_turns"]) + 1):
                examined += 1
                if examined > spec.max_candidates:
                    raise ValueError("candidate limit exceeded; narrow the core or wire tables")
                outcome, candidate = _evaluate(spec, core, material, wire, turns)
                if candidate:
                    results.append(candidate)
                else:
                    rejected[outcome] += 1
    results.sort(key=lambda item: item["total_loss_w"])
    return {"status": "feasible" if results else "infeasible", "candidate_count": examined,
            "feasible_count": len(results), "rejected_by": rejected,
            "best": results[0] if results else None, "candidates": results}
