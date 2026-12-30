"""CC-CV supervisory control, inner-current PI, and averaged cell model."""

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
    # Highest voltage allowed for the cell. A higher charger setting is refused.
    cell_max_voltage_v: float = 4.2
    # The charge stops and latches if the terminal exceeds the setting by this much.
    overvoltage_margin_v: float = 0.05
    # The charge ends when current stays below this in voltage control for the hold time.
    cutoff_current_a: float = 0.1
    cutoff_hold_s: float = 30.0
    cell_resistance_ohm: float = 0.06
    current_stage_tau_s: float = 0.25
    current_kp: float = 2.0
    current_ki: float = 12.0
    voltage_kp: float = 5.0
    voltage_ki: float = 1.0
    log_interval_s: float = 1.0

    def validate(self) -> None:
        for key, value in asdict(self).items():
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{key} must be positive and finite")
        if self.initial_soc >= 1:
            raise ValueError("initial_soc must be below one")
        if self.voltage_limit_v > self.cell_max_voltage_v:
            raise ValueError("voltage_limit_v must not exceed cell_max_voltage_v")
        if self.cutoff_current_a >= self.current_limit_a:
            raise ValueError("cutoff_current_a must be below current_limit_a")
        if self.dt_s > self.current_stage_tau_s / 2:
            raise ValueError("dt_s must not exceed half of current_stage_tau_s")
        # Cell voltage answers current through its resistance, so this product is the loop gain.
        if self.voltage_kp * self.cell_resistance_ohm > 0.5:
            raise ValueError("voltage_kp is too high for this cell resistance; keep their product at or below 0.5")


def _clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)


def simulate(config: ChargerConfig = ChargerConfig()) -> dict[str, Any]:
    config.validate()
    count = int(round(config.duration_s / config.dt_s))
    if count > 2_000_000:
        raise ValueError("simulation exceeds two million steps")
    limit = config.current_limit_a
    soc = config.initial_soc
    current = current_integrator = voltage_integrator = 0.0
    low_current_s = 0.0
    stopped: str | None = None
    stop_time_s: float | None = None
    rows: list[dict[str, float | str]] = []
    max_voltage, max_current, max_current_command = -math.inf, 0.0, 0.0
    entered_cv = False
    log_every = max(1, round(config.log_interval_s / config.dt_s))
    for index in range(count + 1):
        time_s = index * config.dt_s
        ocv = 3.0 + 1.2 * soc
        terminal_v = ocv + current * config.cell_resistance_ohm
        error_v = config.voltage_limit_v - terminal_v

        # Voltage loop. The lower of the two current requests is in control.
        voltage_request = config.voltage_kp * error_v + voltage_integrator
        in_cv = voltage_request < limit
        reference = _clamp(voltage_request, 0.0, limit)

        if stopped is None:
            low_current_s = low_current_s + config.dt_s if in_cv and current < config.cutoff_current_a else 0.0
            if terminal_v > config.voltage_limit_v + config.overvoltage_margin_v:
                stopped = "FAULT_OVERVOLTAGE"
            elif low_current_s >= config.cutoff_hold_s:
                stopped = "DONE"
            if stopped:
                stop_time_s = time_s
        if stopped:
            reference = 0.0

        error_i = reference - current
        command_raw = config.current_kp * error_i + current_integrator
        command = 0.0 if stopped else _clamp(command_raw, 0.0, limit)

        # The voltage request hovers at the limit while its integrator settles. Call it CV once
        # the current is really being reduced.
        mode = stopped or ("CV" if reference < 0.99 * limit else "CC")
        entered_cv = entered_cv or mode == "CV"
        if index % log_every == 0 or index == count:
            rows.append({"time_s": time_s, "soc": soc, "ocv_v": ocv, "cell_voltage_v": terminal_v,
                         "charge_current_a": current, "current_reference_a": reference,
                         "current_command_a": command,
                         "cv_current_request_a": _clamp(voltage_request, 0.0, limit), "mode": mode})
        max_voltage = max(max_voltage, terminal_v)
        max_current = max(max_current, current)
        max_current_command = max(max_current_command, command)

        # Each integrator holds while its output is limited, unless the error unwinds it.
        if command == command_raw or (command_raw > limit and error_i < 0) or (command_raw < 0 and error_i > 0):
            current_integrator = _clamp(current_integrator + config.current_ki * error_i * config.dt_s, 0.0, limit)
        if in_cv:
            voltage_integrator = _clamp(voltage_integrator + config.voltage_ki * error_v * config.dt_s, 0.0, limit)

        current += (command - current) * config.dt_s / config.current_stage_tau_s
        soc += current * config.dt_s / (config.capacity_ah * 3600)
    return {"config": asdict(config), "samples": rows,
            "summary": {"sample_count": len(rows), "max_cell_voltage_v": max_voltage,
                        "max_charge_current_a": max_current, "final_soc": soc,
                        "max_current_command_a": max_current_command,
                        "final_cell_voltage_v": 3.0 + 1.2 * soc + current * config.cell_resistance_ohm,
                        "final_charge_current_a": current,
                        "entered_cv": entered_cv, "stop_reason": stopped, "stop_time_s": stop_time_s}}
