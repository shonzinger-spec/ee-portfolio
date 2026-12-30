"""A transparent, explicitly simulated 800 V class BMS/charger control model."""

from __future__ import annotations

from dataclasses import dataclass
import zlib

import numpy as np

# Sensor ranges. A reading outside them is treated as a failed sensor.
PLAUSIBLE_TEMP_C = (-50.0, 120.0)
PLAUSIBLE_CELL_V = (1.5, 5.0)
PLAUSIBLE_PACK_V = (0.0, 1200.0)
THERMAL_HYSTERESIS_C = 2.0
STATION_VOLTAGE_MARGIN_V = 2.0


@dataclass(frozen=True)
class Pack:
    cells_in_series: int = 216
    capacity_ah: float = 90.0
    initial_soc: float = 0.72
    initial_core_temp_c: float = 25.0
    ambient_temp_c: float = 25.0
    cell_resistance_ohm: float = 0.0008
    pack_heat_capacity_j_per_k: float = 50_000.0
    pack_thermal_resistance_k_per_w: float = 0.04
    cv_cell_voltage_v: float = 4.15
    cv_taper_start_v: float = 4.10
    max_cell_offset_v: float = 0.012
    # Simple linear OCV curve; deliberately illustrative.
    ocv_low_soc_v: float = 3.0
    ocv_full_soc_v: float = 4.12

    def validate(self) -> None:
        numbers = [v for v in self.__dict__.values()]
        if not np.isfinite(numbers).all() or int(self.cells_in_series) != self.cells_in_series:
            raise ValueError("pack values must be finite and the cell count an integer")
        if not PLAUSIBLE_TEMP_C[0] <= self.initial_core_temp_c <= PLAUSIBLE_TEMP_C[1]:
            raise ValueError("initial core temperature is outside the sensor range")
        if self.cells_in_series < 1 or self.capacity_ah <= 0 or self.cell_resistance_ohm <= 0:
            raise ValueError("pack cell count, capacity, and resistance must be positive")
        if self.pack_heat_capacity_j_per_k <= 0 or self.pack_thermal_resistance_k_per_w <= 0:
            raise ValueError("thermal capacitance and resistance must be positive")
        if not 0 <= self.initial_soc <= 1:
            raise ValueError("initial SOC must be in [0, 1]")
        if not self.ocv_low_soc_v < self.cv_taper_start_v < self.cv_cell_voltage_v:
            raise ValueError("OCV/CV thresholds are inconsistent")

    @property
    def pack_resistance_ohm(self) -> float:
        return self.cells_in_series * self.cell_resistance_ohm

    def cell_ocv(self, soc: float) -> float:
        return self.ocv_low_soc_v + np.clip(soc, 0.0, 1.0) * (self.ocv_full_soc_v - self.ocv_low_soc_v)


@dataclass(frozen=True)
class Charger:
    architecture_voltage_v: float = 800.0
    max_output_voltage_v: float = 900.0
    max_power_w: float = 150_000.0
    max_current_a: float = 200.0
    cc_c_rate: float = 1.0
    current_loop_time_constant_s: float = 2.0
    current_slew_a_per_s: float = 20.0
    telemetry_timeout_s: float = 2.0
    cv_taper_fraction: float = 0.15

    def validate(self) -> None:
        if not np.isfinite(list(self.__dict__.values())).all():
            raise ValueError("charger values must be finite")
        if min(self.architecture_voltage_v, self.max_output_voltage_v, self.max_power_w,
               self.max_current_a, self.current_loop_time_constant_s,
               self.current_slew_a_per_s, self.telemetry_timeout_s) <= 0:
            raise ValueError("charger limits and loop constants must be positive")
        if self.cc_c_rate <= 0 or not 0 < self.cv_taper_fraction < 1:
            raise ValueError("C-rate and CV taper fraction must be positive and less than one")


@dataclass(frozen=True)
class BmsTelegram:
    sequence: int
    timestamp_s: float
    soc: float
    core_temp_c: float
    max_cell_terminal_v: float
    max_cell_ocv_v: float
    pack_terminal_v: float
    crc32: int


def _telegram_payload(sequence: int, timestamp_s: float, soc: float, core_temp_c: float,
                      max_cell_terminal_v: float, max_cell_ocv_v: float,
                      pack_terminal_v: float) -> bytes:
    values = (sequence, f"{timestamp_s:.6f}", f"{soc:.9f}", f"{core_temp_c:.6f}",
              f"{max_cell_terminal_v:.9f}", f"{max_cell_ocv_v:.9f}", f"{pack_terminal_v:.6f}")
    return "|".join(map(str, values)).encode("ascii")


def make_telegram(sequence: int, timestamp_s: float, soc: float, core_temp_c: float,
                  max_cell_terminal_v: float, max_cell_ocv_v: float,
                  pack_terminal_v: float) -> BmsTelegram:
    payload = _telegram_payload(sequence, timestamp_s, soc, core_temp_c,
                                max_cell_terminal_v, max_cell_ocv_v, pack_terminal_v)
    return BmsTelegram(sequence, timestamp_s, soc, core_temp_c, max_cell_terminal_v,
                       max_cell_ocv_v, pack_terminal_v, zlib.crc32(payload))


def telegram_valid(frame: BmsTelegram, expected_sequence: int, now_s: float,
                   timeout_s: float) -> bool:
    payload = _telegram_payload(frame.sequence, frame.timestamp_s, frame.soc,
                                frame.core_temp_c, frame.max_cell_terminal_v,
                                frame.max_cell_ocv_v, frame.pack_terminal_v)
    if zlib.crc32(payload) != frame.crc32 or frame.sequence != expected_sequence:
        return False
    age = now_s - frame.timestamp_s
    # Written so that NaN fails every comparison and rejects the frame.
    return bool(0 <= age <= timeout_s and 0 <= frame.soc <= 1
                and PLAUSIBLE_TEMP_C[0] <= frame.core_temp_c <= PLAUSIBLE_TEMP_C[1]
                and PLAUSIBLE_CELL_V[0] <= frame.max_cell_terminal_v <= PLAUSIBLE_CELL_V[1]
                and PLAUSIBLE_CELL_V[0] <= frame.max_cell_ocv_v <= PLAUSIBLE_CELL_V[1]
                and PLAUSIBLE_PACK_V[0] <= frame.pack_terminal_v <= PLAUSIBLE_PACK_V[1])


def thermal_level(core_temp_c: float, previous: int = 0) -> int:
    """Hot level 0-3 at inclusive 45/50/55 C steps. A level clears 2 C below its step."""
    if not np.isfinite(core_temp_c):
        return 3
    level = sum(core_temp_c >= step for step in (45.0, 50.0, 55.0))
    held = sum(core_temp_c >= step - THERMAL_HYSTERESIS_C for step in (45.0, 50.0, 55.0))
    return max(level, min(previous, held))


def thermal_current_limit(profile_current_a: float, core_temp_c: float,
                          previous_level: int = 0) -> tuple[float, str]:
    """Apply the stepped hot profile, no charging below 0 C, and 30% from 0 to 10 C."""
    level = thermal_level(core_temp_c, previous_level)
    if level == 3:
        return 0.0, "THERMAL_CUTOFF"
    if level == 2:
        return profile_current_a * 0.65, "THERMAL_LEVEL_2"
    if level == 1:
        return profile_current_a * 0.75, "THERMAL_LEVEL_1"
    if core_temp_c < 0.0:
        return 0.0, "COLD_STOP"
    if core_temp_c < 10.0:
        return profile_current_a * 0.30, "COLD_LIMIT"
    return profile_current_a, "CC"


def simulate(duration_s: float = 3600.0, dt_s: float = 1.0,
             pack: Pack | None = None, charger: Charger | None = None,
             corrupt_sequence: int | None = None) -> dict:
    """Run synthetic pack plant, BMS telemetry, outer CC/CV, and inner current loop.

    Cell terminal voltage includes OCV, ohmic drop, a small SOC-dependent mismatch,
    and a one-RC polarization state. The prescribed thermal limit is a latched stop
    at 55 C for this session. Bad telemetry, a cutoff, and completion open the output at
    once; every other change follows the current loop and its slew limit both ways.
    """
    p, c = pack or Pack(), charger or Charger()
    p.validate(); c.validate()
    if duration_s <= 0 or dt_s <= 0:
        raise ValueError("duration and timestep must be positive")
    if dt_s > c.current_loop_time_constant_s:
        raise ValueError("timestep must not exceed the current-loop time constant")
    n = int(np.ceil(duration_s / dt_s))
    time = np.arange(n + 1, dtype=float) * dt_s
    soc = np.zeros(n + 1); soc[0] = p.initial_soc
    temp = np.zeros(n + 1); temp[0] = p.initial_core_temp_c
    current = np.zeros(n + 1)
    pack_v = np.zeros(n + 1); max_cell_v = np.zeros(n + 1); max_cell_ocv = np.zeros(n + 1)
    target = np.zeros(n + 1); current_limit = np.zeros(n + 1); status = ["INIT"] * (n + 1)
    crc_ok = np.ones(n + 1, dtype=bool); polarization = 0.0
    polarization_tau_s, polarization_r_ohm_cell = 20.0, 0.00015
    thermal_latched_off = False
    hot_level = 0
    last_seq = -1

    for k, now in enumerate(time):
        base_ocv = p.cell_ocv(soc[k])
        # The cell with highest initial offset controls the safety limit.
        max_cell_ocv[k] = base_ocv + p.max_cell_offset_v
        max_cell_v[k] = max_cell_ocv[k] + current[k] * p.cell_resistance_ohm + polarization
        pack_v[k] = p.cells_in_series * (base_ocv + current[k] * p.cell_resistance_ohm + polarization)
        if k == n:
            break

        frame = make_telegram(k, now, soc[k], temp[k], max_cell_v[k], max_cell_ocv[k], pack_v[k])
        if corrupt_sequence == k:
            frame = BmsTelegram(**{**frame.__dict__, "crc32": frame.crc32 ^ 1})
        valid = telegram_valid(frame, expected_sequence=k, now_s=now,
                               timeout_s=c.telemetry_timeout_s)
        crc_ok[k] = valid
        if not valid or frame.sequence <= last_seq:
            desired = 0.0; mode = "COMM_FAULT"; stop = True
        else:
            last_seq = frame.sequence; stop = False
            # Station power limit, allowing for the voltage rise that the current itself causes.
            source_v = max(frame.pack_terminal_v - current[k] * p.pack_resistance_ohm, 1.0)
            power_a = 2 * 0.999 * c.max_power_w / (
                source_v + np.sqrt(source_v**2 + 4 * p.pack_resistance_ohm * c.max_power_w))
            profile_a = min(c.cc_c_rate * p.capacity_ah, c.max_current_a, power_a)
            thermal_a, thermal_mode = thermal_current_limit(profile_a, frame.core_temp_c, hot_level)
            hot_level = thermal_level(frame.core_temp_c, hot_level)
            if thermal_mode == "THERMAL_CUTOFF":
                thermal_latched_off = True
            # Outer loop: CC cap, cell-voltage CV taper, and an ohmic voltage headroom cap.
            remaining = max(0.0, p.cv_cell_voltage_v - frame.max_cell_terminal_v)
            taper_span = p.cv_cell_voltage_v - p.cv_taper_start_v
            cv_a = profile_a * min(1.0, remaining / max(taper_span, 1e-9))
            voltage_headroom_a = current[k] + remaining / p.cell_resistance_ohm
            # Ease off as the pack nears the station's voltage limit, with a hard stop at the limit.
            station_a = current[k] + (c.max_output_voltage_v - STATION_VOLTAGE_MARGIN_V
                                      - frame.pack_terminal_v) / p.pack_resistance_ohm
            desired = min(profile_a, thermal_a, cv_a, max(0.0, voltage_headroom_a), max(0.0, station_a))
            if thermal_latched_off:
                desired = 0.0; mode = "THERMAL_CUTOFF"; stop = True
            elif thermal_mode == "COLD_STOP":
                desired = 0.0; mode = thermal_mode; stop = True
            elif frame.pack_terminal_v >= c.max_output_voltage_v:
                desired = 0.0; mode = "STATION_VOLTAGE_STOP"; stop = True
            elif frame.soc >= 1.0:
                desired = 0.0; mode = "COMPLETE"; stop = True
            elif thermal_mode != "CC":
                mode = thermal_mode
            elif desired < profile_a and desired == max(0.0, station_a):
                mode = "STATION_VOLTAGE_LIMIT"
            elif frame.max_cell_terminal_v >= p.cv_taper_start_v:
                mode = "CV"
            else:
                mode = "CC"

        # Inner charger current loop: first-order tracking and bounded slew. A stop opens at once.
        error = desired - current[k]
        delta_i = np.clip(error * dt_s / c.current_loop_time_constant_s,
                          -c.current_slew_a_per_s * dt_s, c.current_slew_a_per_s * dt_s)
        current[k + 1] = 0.0 if stop else max(0.0, current[k] + delta_i)
        target[k] = desired; current_limit[k] = profile_a if valid else 0.0
        status[k] = mode

        # Pack plant: coulomb counting, per-cell I²R + polarization heating, lumped core.
        soc[k + 1] = min(1.0, soc[k] + current[k + 1] * dt_s / (p.capacity_ah * 3600.0))
        heat_w = (current[k + 1] ** 2 * p.pack_resistance_ohm
                  + current[k + 1] * polarization * p.cells_in_series)
        cooling_w = (temp[k] - p.ambient_temp_c) / p.pack_thermal_resistance_k_per_w
        temp[k + 1] = temp[k] + (heat_w - cooling_w) * dt_s / p.pack_heat_capacity_j_per_k
        polarization += (current[k + 1] * polarization_r_ohm_cell - polarization) * dt_s / polarization_tau_s
    status[-1] = status[-2]
    # Recompute final observations using final state.
    final_ocv = p.cell_ocv(soc[-1])
    max_cell_ocv[-1] = final_ocv + p.max_cell_offset_v
    max_cell_v[-1] = max_cell_ocv[-1] + current[-1] * p.cell_resistance_ohm + polarization
    pack_v[-1] = p.cells_in_series * (final_ocv + current[-1] * p.cell_resistance_ohm + polarization)
    return {
        "time_s": time, "soc": soc, "core_temp_c": temp, "current_a": current,
        "current_target_a": target, "current_limit_a": current_limit,
        "pack_voltage_v": pack_v, "max_cell_terminal_v": max_cell_v,
        "status": np.asarray(status), "telemetry_valid": crc_ok,
        "summary": {
            "duration_s": float(time[-1]), "architecture_voltage_v": c.architecture_voltage_v,
            "pack_series_cells": p.cells_in_series, "initial_soc": float(soc[0]),
            "final_soc": float(soc[-1]), "initial_core_temp_c": float(temp[0]),
            "max_core_temp_c": float(np.max(temp)), "final_core_temp_c": float(temp[-1]),
            "max_cell_terminal_v": float(np.max(max_cell_v)),
            "max_pack_terminal_v": float(np.max(pack_v)),
            "peak_charge_current_a": float(np.max(current)),
            "charge_energy_kwh": float(np.sum(pack_v[:-1] * current[1:] * np.diff(time)) / 3.6e6),
            "thermal_cutoff": bool(np.any(np.asarray(status) == "THERMAL_CUTOFF")),
            "communication_fault": bool(np.any(np.asarray(status) == "COMM_FAULT")),
            "mode_seconds": {str(s): int(np.count_nonzero(np.asarray(status) == s))
                             for s in np.unique(status)},
            "pack_assumptions": p.__dict__, "charger_assumptions": c.__dict__,
        },
    }
