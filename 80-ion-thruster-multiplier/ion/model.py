from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Config:
    bus_voltage_v: float = 28.0
    transformer_ratio: float = 1.90
    resonant_gain: float = 0.98
    switching_frequency_hz: float = 25_000.0
    stages: int = 10
    stage_capacitance_f: float = 100e-6
    diode_drop_v: float = 0.65
    charge_path_resistance_ohm: float = 1.0
    load_current_a: float = 0.05
    converter_efficiency: float = 0.82
    source_resistance_ohm: float = 0.15
    simulation_time_s: float = 0.04
    steps_per_period: int = 80
    capture_every_steps: int = 40

    def validate(self) -> None:
        for name in ("bus_voltage_v", "transformer_ratio", "resonant_gain", "switching_frequency_hz",
                     "stage_capacitance_f", "diode_drop_v", "charge_path_resistance_ohm",
                     "load_current_a", "converter_efficiency", "source_resistance_ohm", "simulation_time_s"):
            if not math.isfinite(getattr(self, name)):
                raise ValueError(f"{name} must be finite")
        for name in ("bus_voltage_v", "transformer_ratio", "resonant_gain", "switching_frequency_hz",
                     "stage_capacitance_f", "charge_path_resistance_ohm", "converter_efficiency",
                     "simulation_time_s", "steps_per_period"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.stages < 2 or self.load_current_a < 0 or self.diode_drop_v < 0 or self.source_resistance_ohm < 0:
            raise ValueError("invalid stage count, load, diode drop, or source resistance")
        if self.converter_efficiency > 1 or self.capture_every_steps < 1:
            raise ValueError("efficiency must be <= 1 and capture interval positive")

    @property
    def period_s(self) -> float:
        return 1 / self.switching_frequency_hz

    @property
    def dt_s(self) -> float:
        return self.period_s / self.steps_per_period

    @property
    def secondary_peak_v(self) -> float:
        # Fundamental-equivalent output of the resonant push-pull transformer.
        return self.bus_voltage_v * self.transformer_ratio * self.resonant_gain

    @property
    def ideal_no_load_v(self) -> float:
        return self.stages * max(0.0, 2 * self.secondary_peak_v - 2 * self.diode_drop_v)


@dataclass(frozen=True)
class Sample:
    time_s: float
    secondary_v: float
    output_v: float
    load_current_a: float
    input_current_a: float
    input_bus_v: float
    stage_min_v: float
    stage_max_v: float


def simulate(cfg: Config = Config()) -> tuple[list[Sample], dict[str, float]]:
    cfg.validate()
    count = math.ceil(cfg.simulation_time_s / cfg.dt_s)
    caps = [0.0] * cfg.stages
    rows: list[Sample] = []
    for n in range(count + 1):
        t = min(n * cfg.dt_s, cfg.simulation_time_s)
        phase = 2 * math.pi * (t % cfg.period_s) / cfg.period_s
        output = sum(caps)
        pout = max(0.0, output * cfg.load_current_a)
        iin = pout / max(cfg.bus_voltage_v * cfg.converter_efficiency, 1e-9)
        bus_v = max(0.0, cfg.bus_voltage_v - cfg.source_resistance_ohm * iin)
        secondary_peak = bus_v * cfg.transformer_ratio * cfg.resonant_gain
        secondary = secondary_peak * math.sin(phase)
        if n % cfg.capture_every_steps == 0 or n == count:
            rows.append(Sample(t, secondary, output, cfg.load_current_a, iin, bus_v, min(caps), max(caps)))
        if n == count:
            break
        step_dt = min(cfg.dt_s, cfg.simulation_time_s - t)
        # Alternating half-cycle charge pulses represent the push-pull/rectifier
        # polarity sequence. Each multiplier-cap state has a finite RC charging
        # path, a diode-drop-limited target, and output-load discharge.
        half_cycle = 0 if phase < math.pi else 1
        source_fraction = abs(math.sin(phase))
        target_stage_v = max(0.0, 2 * secondary_peak - 2 * cfg.diode_drop_v)
        for i in range(cfg.stages):
            stage_ready = i == 0 or caps[i - 1] >= 0.55 * target_stage_v
            charge_phase = (i % 2) == half_cycle
            if stage_ready and charge_phase and source_fraction > 0.55:
                charge_current = max(0.0, (target_stage_v - caps[i]) / cfg.charge_path_resistance_ohm)
                caps[i] += charge_current * step_dt / cfg.stage_capacitance_f
                caps[i] = min(target_stage_v, caps[i])
            stage_load = cfg.load_current_a * (cfg.stages - i)
            caps[i] = max(0.0, caps[i] - stage_load * step_dt / cfg.stage_capacitance_f)
    settled = [r.output_v for r in rows if r.time_s >= max(0.0, cfg.simulation_time_s - 5 * cfg.period_s)]
    if not settled:
        settled = [r.output_v for r in rows]
    ripple = max(settled) - min(settled)
    summary = {
        "switching_frequency_hz": cfg.switching_frequency_hz,
        "stages": cfg.stages,
        "secondary_peak_v": cfg.secondary_peak_v,
        "ideal_no_load_voltage_v": cfg.ideal_no_load_v,
        "settled_mean_output_v": sum(settled) / len(settled),
        "settled_min_output_v": min(settled),
        "settled_max_output_v": max(settled),
        "settled_ripple_v_pp": ripple,
        "settled_ripple_percent": 100 * ripple / max(sum(settled) / len(settled), 1e-9),
        "final_input_current_a": rows[-1].input_current_a,
        "final_input_bus_v": rows[-1].input_bus_v,
        "voltage_error_from_1000v": rows[-1].output_v - 1000.0,
        "sample_count": len(rows),
    }
    return rows, summary
