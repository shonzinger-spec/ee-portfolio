"""Switched simulation of a half-wave Cockcroft-Walton multiplier fed from a 28 V bus."""

from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Config:
    bus_voltage_v: float = 28.0
    transformer_ratio: float = 2.0
    resonant_gain: float = 0.98
    switching_frequency_hz: float = 25_000.0
    stages: int = 10
    stage_capacitance_f: float = 20e-6
    diode_drop_v: float = 0.65
    charge_path_resistance_ohm: float = 1.0
    load_current_a: float = 0.05
    converter_efficiency: float = 0.82
    source_resistance_ohm: float = 0.15
    bus_capacitance_f: float = 2e-3
    simulation_time_s: float = 0.04
    steps_per_period: int = 200

    def validate(self) -> None:
        if not all(math.isfinite(v) for v in vars(self).values()):
            raise ValueError("every setting must be finite")
        for name in ("bus_voltage_v", "transformer_ratio", "resonant_gain", "switching_frequency_hz",
                     "stage_capacitance_f", "charge_path_resistance_ohm", "converter_efficiency",
                     "source_resistance_ohm", "bus_capacitance_f", "simulation_time_s"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.stages != int(self.stages) or not 1 <= self.stages <= 40:
            raise ValueError("stages must be a whole number from 1 to 40")
        if self.steps_per_period != int(self.steps_per_period) or self.steps_per_period < 40:
            raise ValueError("steps_per_period must be a whole number of at least 40")
        if self.load_current_a < 0 or self.diode_drop_v < 0 or self.converter_efficiency > 1:
            raise ValueError("load and diode drop must be nonnegative and efficiency at most 1")
        if self.simulation_time_s < 10 * self.period_s:
            raise ValueError("simulate at least ten switching periods")
        # Explicit integration needs steps shorter than the fastest charging path,
        # which speeds up with the square of the stage count.
        fastest = (0.82 + 1.2 / self.stages) * self.stages ** 2 / (self.charge_path_resistance_ohm * self.stage_capacitance_f)
        if fastest * self.dt_s > 1.2:
            raise ValueError("time step too long for these capacitors: raise steps_per_period")

    @property
    def period_s(self) -> float:
        return 1 / self.switching_frequency_hz

    @property
    def dt_s(self) -> float:
        return self.period_s / self.steps_per_period

    @property
    def gain(self) -> float:
        return self.transformer_ratio * self.resonant_gain

    @property
    def secondary_peak_v(self) -> float:
        """Peak with no input sag."""
        return self.bus_voltage_v * self.gain

    @property
    def ideal_no_load_v(self) -> float:
        return self.stages * max(0.0, 2 * self.secondary_peak_v - 2 * self.diode_drop_v)

    @property
    def textbook_drop_v(self) -> float:
        """Classic Cockcroft-Walton load drop: ideal diodes, no resistance, stiff source."""
        n = self.stages
        return self.load_current_a / (self.switching_frequency_hz * self.stage_capacitance_f) * (
            2 * n ** 3 / 3 + n ** 2 / 2 - n / 6)

    @property
    def textbook_ripple_v(self) -> float:
        n = self.stages
        return self.load_current_a / (self.switching_frequency_hz * self.stage_capacitance_f) * n * (n + 1) / 2


@dataclass(frozen=True)
class Sample:
    time_s: float
    secondary_peak_v: float  # amplitude of the drive at this moment
    output_v: float
    load_current_a: float
    input_current_a: float
    input_bus_v: float
    stage_min_v: float
    stage_max_v: float


def simulate(cfg: Config = Config()) -> tuple[list[Sample], list[tuple[float, float, float, float]], dict[str, float]]:
    """Return one sample per switching period, the last three periods in full, and a summary.

    Each stage has two capacitors and two diodes. The "AC" column rides on the
    secondary; the "DC" column stands on ground and its top is the output.
    """
    cfg.validate()
    n = int(cfg.stages)
    per_period = int(cfg.steps_per_period)
    dt = cfg.dt_s
    periods = math.ceil(cfg.simulation_time_s * cfg.switching_frequency_hz - 1e-9)
    drive = [cfg.gain * math.sin(2 * math.pi * k / per_period) for k in range(per_period)]
    ac = [0.0] * n
    dc = [0.0] * n
    into_ac = [0.0] * (n + 1)  # current from each DC node up into the AC column; the last stays zero
    into_dc = [0.0] * n
    bus = cfg.bus_voltage_v
    per_cap = dt / cfg.stage_capacitance_f
    drop, resistance = cfg.diode_drop_v, cfg.charge_path_resistance_ohm
    battery_j = load_j = diode_j = path_j = source_j = converter_j = 0.0
    peak_input = 0.0
    samples: list[Sample] = []
    detail: list[tuple[float, float, float, float]] = []
    output_by_period: list[tuple[float, float, float]] = []

    for period in range(periods):
        start_battery = battery_j
        low, high, total = math.inf, -math.inf, 0.0
        at_start = (bus, sum(dc), min(dc), max(dc), min(1.0, sum(dc) / 10.0))
        for k in range(per_period):
            secondary = drive[k] * bus
            up, down = secondary, 0.0
            for j in range(n):
                up += ac[j]
                current = (down - up - drop) / resistance
                into_ac[j] = current if current > 0.0 else 0.0
                down += dc[j]
                current = (up - down - drop) / resistance
                into_dc[j] = current if current > 0.0 else 0.0
            output = down
            # Constant-current load that lets go as the voltage nears zero.
            load = cfg.load_current_a * min(1.0, output / 10.0)
            low, high, total = min(low, output), max(high, output), total + output
            if period >= periods - 3:
                detail.append(((period * per_period + k) * dt, secondary, output, bus))

            # Charge through each capacitor is all that enters or leaves the column above it.
            up_flow, down_flow = 0.0, -load
            for j in range(n - 1, -1, -1):
                up_flow += into_dc[j] - into_ac[j]
                ac[j] -= up_flow * per_cap
                down_flow += into_dc[j] - into_ac[j + 1]
                dc[j] += down_flow * per_cap

            secondary_w = secondary * up_flow
            eta = cfg.converter_efficiency
            drawn_w = secondary_w / eta if secondary_w > 0 else secondary_w * eta
            battery = (cfg.bus_voltage_v - bus) / cfg.source_resistance_ohm
            for current in (*into_ac, *into_dc):
                if current:
                    diode_j += drop * current * dt
                    path_j += resistance * current * current * dt
            battery_j += cfg.bus_voltage_v * battery * dt
            load_j += output * load * dt
            source_j += cfg.source_resistance_ohm * battery * battery * dt
            converter_j += (drawn_w - secondary_w) * dt
            bus = max(1e-3, bus + (battery - drawn_w / bus) * dt / cfg.bus_capacitance_f)
        average_input = (battery_j - start_battery) / cfg.bus_voltage_v / cfg.period_s
        peak_input = max(peak_input, average_input)
        output_by_period.append((total / per_period, low, high))
        samples.append(Sample(period * cfg.period_s, cfg.gain * at_start[0], at_start[1], cfg.load_current_a * at_start[4],
                              average_input, at_start[0], at_start[2], at_start[3]))

    stored_j = 0.5 * cfg.stage_capacitance_f * sum(v * v for v in ac + dc)
    stored_j += 0.5 * cfg.bus_capacitance_f * (bus ** 2 - cfg.bus_voltage_v ** 2)
    used_j = load_j + diode_j + path_j + source_j + converter_j + stored_j
    mean, _, _ = output_by_period[-1]
    earlier = output_by_period[max(0, periods - 1 - max(1, periods // 10))][0]
    settled = abs(mean - earlier) <= 0.002 * max(abs(mean), 1.0)
    summary = {
        "switching_frequency_hz": cfg.switching_frequency_hz,
        "stages": n,
        "secondary_peak_no_sag_v": cfg.secondary_peak_v,
        "ideal_no_load_voltage_v": cfg.ideal_no_load_v,
        "settled": settled,
        "mean_output_v": mean,
        "ripple_v_pp": output_by_period[-1][2] - output_by_period[-1][1],
        "textbook_load_drop_v": cfg.textbook_drop_v,
        "textbook_ripple_v_pp": cfg.textbook_ripple_v,
        "voltage_error_from_1000v": mean - 1000.0,
        "time_to_95_percent_s": next(k * cfg.period_s for k, v in enumerate(output_by_period) if v[0] >= 0.95 * mean),
        "peak_input_current_a": peak_input,
        "final_input_current_a": samples[-1].input_current_a,
        "final_input_bus_v": bus,
        "energy_from_supply_j": battery_j,
        "energy_to_load_j": load_j,
        "energy_stored_j": stored_j,
        "energy_lost_j": diode_j + path_j + source_j + converter_j,
        "energy_imbalance_percent": 100 * (battery_j - used_j) / max(battery_j, 1e-12),
        "sample_count": len(samples),
    }
    return samples, detail, summary
