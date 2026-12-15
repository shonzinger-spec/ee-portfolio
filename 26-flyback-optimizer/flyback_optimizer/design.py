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
    peak_primary_current_a: float
    input_voltage_v: float
    duty_cycle: float
    output_power_w: float
    max_flux_density_t: float
    max_temperature_c: float
    window_fill_limit: float = 0.35
    max_candidates: int = 100000

    @classmethod
    def from_json(cls, path: str | Path) -> "DesignSpec":
        values = json.loads(Path(path).read_text())
        spec = cls(**values)
        for name, value in asdict(spec).items():
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be positive and finite")
        if spec.duty_cycle >= 1:
            raise ValueError("duty_cycle must be below 1")
        if spec.window_fill_limit >= 1:
            raise ValueError("window_fill_limit must be below 1")
        return spec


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


def skin_depth_m(frequency_hz: float, temperature_c: float) -> float:
    rho = COPPER_RESISTIVITY * (1 + COPPER_TEMP_COEFF * (temperature_c - 20))
    return math.sqrt(rho / (math.pi * frequency_hz * MU0))


def ac_resistance_factor(wire_diameter_m: float, skin_depth: float, layers: int) -> float:
    """Conservative screening multiplier: skin term plus layered proximity term."""
    ratio = wire_diameter_m / (2 * skin_depth)
    skin = max(1.0, ratio / math.tanh(min(ratio, 50)))
    proximity = 1 + 0.04 * max(layers - 1, 0) ** 2 * ratio**2
    return skin * proximity


def optimize(spec: DesignSpec, cores: list[dict[str, str]], materials: list[dict[str, str]]) -> dict[str, Any]:
    material_by_id = {row["material_id"]: row for row in materials}
    results: list[dict[str, Any]] = []
    examined = 0
    for core in cores:
        material = material_by_id.get(core["material_id"])
        if material is None:
            raise ValueError(f"core {core.get('core_id')} references missing material")
        ae = _number(core, "Ae_mm2") * 1e-6
        aw = _number(core, "Aw_mm2") * 1e-6
        mlt = _number(core, "MLT_mm") * 1e-3
        le = _number(core, "le_mm") * 1e-3
        window_area = aw
        volume = ae * le
        b_limit_material = _number(material, "Bsat_T")
        max_flux = min(spec.max_flux_density_t, b_limit_material)
        k = _number(material, "steinmetz_k")
        alpha = _number(material, "steinmetz_alpha")
        beta = _number(material, "steinmetz_beta")
        density = _number(material, "density_kg_m3")
        conductivity = _number(material, "thermal_conductivity_w_mk")
        for wire in read_csv(core["wire_table"]):
            diameter = _number(wire, "bare_diameter_mm") * 1e-3
            area = math.pi * diameter**2 / 4
            for turns in range(1, int(core.get("max_turns", 200)) + 1):
                examined += 1
                if examined > spec.max_candidates:
                    raise ValueError("candidate limit exceeded; narrow the core or wire tables")
                flux_density = spec.primary_inductance_h * spec.peak_primary_current_a / (turns * ae)
                if flux_density >= max_flux:
                    continue
                # Gap-dominated approximation: L = N² mu0 Ae / g.
                gap_m = MU0 * ae * turns**2 / spec.primary_inductance_h
                if gap_m <= 0 or gap_m > _number(core, "max_gap_mm") * 1e-3:
                    continue
                layers = math.ceil(turns * area / (window_area * spec.window_fill_limit))
                fill = turns * area / window_area
                if layers > int(core.get("max_layers", 12)) or fill > spec.window_fill_limit:
                    continue
                primary_copper_m = turns * mlt
                rho_hot = COPPER_RESISTIVITY * (1 + COPPER_TEMP_COEFF * (spec.max_temperature_c - 20))
                rdc = rho_hot * primary_copper_m / area
                skin = skin_depth_m(spec.frequency_hz, spec.max_temperature_c)
                rac_factor = ac_resistance_factor(diameter, skin, layers)
                # Triangular DCM-like current is approximated by Ipk/sqrt(3); caller supplies Ipk.
                irms = spec.peak_primary_current_a / math.sqrt(3)
                copper_loss = irms**2 * rdc * rac_factor
                core_loss_density = k * spec.frequency_hz**alpha * flux_density**beta
                core_loss = core_loss_density * volume
                total_loss = copper_loss + core_loss
                # Lumped core-to-surface plus convection estimate; screening only.
                surface_area = max(2 * (ae * math.sqrt(ae) + ae * le + math.sqrt(ae) * le), 1e-8)
                thermal_r = (0.5 * math.sqrt(ae)) / (conductivity * surface_area) + 1 / (30 * surface_area)
                temperature_rise = total_loss * thermal_r
                estimated_temperature = 25.0 + temperature_rise
                if estimated_temperature > spec.max_temperature_c:
                    continue
                efficiency = spec.output_power_w / (spec.output_power_w + total_loss)
                results.append({
                    "core_id": core["core_id"], "material_id": material["material_id"],
                    "wire_id": wire["wire_id"], "turns": turns, "layers": layers,
                    "window_fill_fraction": fill, "gap_mm": gap_m * 1e3,
                    "flux_density_t": flux_density, "skin_depth_mm": skin * 1e3,
                    "ac_resistance_factor": rac_factor, "copper_loss_w": copper_loss,
                    "core_loss_w": core_loss, "total_loss_w": total_loss,
                    "estimated_temperature_rise_c": temperature_rise,
                    "estimated_core_temperature_c": estimated_temperature,
                    "estimated_efficiency_fraction": efficiency,
                    "core_mass_kg": volume * density,
                })
    results.sort(key=lambda item: (item["total_loss_w"], item["estimated_temperature_rise_c"]))
    return {"status": "feasible" if results else "infeasible", "candidate_count": examined,
            "feasible_count": len(results), "best": results[0] if results else None,
            "candidates": results}

