"""CC-CV supervisory blend, inner-current PI, and averaged cell model."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any


@dataclass(frozen=True)
class ChargerConfig:
    dt_s: float = 0.1
    duration_s: float = 14_400.0
    capacity_ah: float = 2.0
    initial_soc: float = 0.2
    current_limit_a: float = 1.0
    voltage_limit_v: float = 4.2
    transition_band_v: float = 0.03
    cell_resistance_ohm: float = 0.06
    current_stage_tau_s: float = 0.25
    current_kp: float = 2.0
    current_ki: float = 12.0
    voltage_kp: float = 5.0
    voltage_ki: float = 1.0
    voltage_integrator_limit_a: float = 1.0
    log_interval_s: float = 1.0

    def validate(self) -> None:
        for key, value in asdict(self).items():
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{key} must be positive and finite")
        if self.initial_soc >= 1 or self.transition_band_v >= self.voltage_limit_v:
            raise ValueError("initial_soc must be below one and transition band below voltage limit")


def _smoothstep(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def simulate(config: ChargerConfig = ChargerConfig()) -> dict[str, Any]:
    config.validate()
    count = int(config.duration_s / config.dt_s)
    if count > 2_000_000:
        raise ValueError("simulation exceeds two million steps")
    soc = config.initial_soc
    current = 0.0
    current_integrator = 0.0
    voltage_integrator = 0.0
    prior_blend = 0.0
    rows: list[dict[str, float | str]] = []
    max_voltage = -math.inf
    max_current = 0.0
    max_current_command = 0.0
    for index in range(count + 1):
        time_s = index * config.dt_s
        ocv = 3.0 + 1.2 * soc
        terminal_v = ocv + current * config.cell_resistance_ohm
        error_v = config.voltage_limit_v - terminal_v
        blend = _smoothstep((terminal_v - (config.voltage_limit_v - config.transition_band_v)) / config.transition_band_v)
        if prior_blend == 0 and blend > 0:
            # Track the existing CC request at entry; CV does not jump on takeover.
            voltage_integrator = min(max(current - config.voltage_kp * error_v, 0.0), config.voltage_integrator_limit_a)
        raw_cv = config.voltage_kp * error_v + voltage_integrator
        cv_current = min(max(raw_cv, 0.0), config.current_limit_a)
        reference = (1 - blend) * config.current_limit_a + blend * cv_current
        error_i = reference - current
        current_raw = config.current_kp * error_i + current_integrator
        current_command = min(max(current_raw, 0.0), config.current_limit_a)

        if index % max(1, round(config.log_interval_s / config.dt_s)) == 0 or index == count:
            rows.append({"time_s": time_s, "soc": soc, "ocv_v": ocv, "cell_voltage_v": terminal_v,
                         "charge_current_a": current, "current_reference_a": reference,
                         "current_command_a": current_command,
                         "cv_current_request_a": cv_current, "cv_blend": blend,
                         "mode": "CV" if blend >= 0.5 else "CC"})
        max_voltage = max(max_voltage, terminal_v)
        max_current = max(max_current, current)
        max_current_command = max(max_current_command, current_command)
        if current_command < config.current_limit_a or error_i < 0:
            current_integrator += config.current_ki * error_i * config.dt_s
            current_integrator = min(max(current_integrator, 0.0), config.current_limit_a)
        if blend > 0 and (0 <= raw_cv <= config.current_limit_a or (raw_cv >= config.current_limit_a and error_v < 0) or (raw_cv <= 0 and error_v > 0)):
            voltage_integrator += config.voltage_ki * error_v * config.dt_s
            voltage_integrator = min(max(voltage_integrator, 0.0), config.voltage_integrator_limit_a)

        current += (current_command - current) * min(config.dt_s / config.current_stage_tau_s, 1.0)
        soc = min(max(soc + current * config.dt_s / (config.capacity_ah * 3600), 0.0), 1.0)
        prior_blend = blend
    return {"config": asdict(config), "samples": rows,
            "summary": {"sample_count": len(rows), "max_cell_voltage_v": max_voltage,
                        "max_charge_current_a": max_current, "final_soc": soc,
                        "max_current_command_a": max_current_command,
                        "final_cell_voltage_v": 3.0 + 1.2 * soc + current * config.cell_resistance_ohm,
                        "final_charge_current_a": current,
                        "entered_cv": any(row["mode"] == "CV" for row in rows)}}
