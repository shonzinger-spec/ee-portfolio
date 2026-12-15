from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable


@dataclass(frozen=True)
class Config:
    load_mw: float = 2.0
    bus_base_mw: float = 5.0
    bus_inertia_s: float = 4.0
    nominal_hz: float = 60.0
    flywheel_inertia_kgm2: float = 120.0
    flywheel_initial_rpm: float = 6000.0
    flywheel_min_rpm: float = 3600.0
    flywheel_max_power_mw: float = 2.5
    converter_efficiency: float = 0.94
    converter_tau_s: float = 0.025
    flywheel_power_slew_mw_s: float = 100.0
    frequency_damping_mw_hz: float = 0.25
    sync_phase_limit_deg: float = 10.0
    sync_frequency_limit_hz: float = 0.10
    generator_rating_mw: float = 2.5
    generator_count: int = 2
    generator_start_offsets_s: tuple[float, ...] = (0.5, 1.5)
    crank_duration_s: float = 1.5
    runup_duration_s: float = 2.0
    generator_ramp_s: float = 0.75
    sync_phase_trim_gain: float = 2.0
    max_sync_trim_hz: float = 0.5

    def validate(self) -> None:
        if self.load_mw <= 0 or self.bus_base_mw <= 0 or self.bus_inertia_s <= 0:
            raise ValueError("load, bus base, and bus inertia must be positive")
        if self.flywheel_inertia_kgm2 <= 0 or self.flywheel_initial_rpm <= self.flywheel_min_rpm:
            raise ValueError("flywheel inertia must be positive and initial speed above minimum")
        if not 0 < self.converter_efficiency <= 1:
            raise ValueError("converter efficiency must be in (0, 1]")
        if self.generator_count < 1 or len(self.generator_start_offsets_s) != self.generator_count:
            raise ValueError("one start offset is required per generator")
        if any(t < 0 for t in self.generator_start_offsets_s):
            raise ValueError("generator start offsets must be nonnegative")

    @property
    def initial_energy_j(self) -> float:
        omega = self.flywheel_initial_rpm * 2 * math.pi / 60
        return 0.5 * self.flywheel_inertia_kgm2 * omega**2

    @property
    def minimum_energy_j(self) -> float:
        omega = self.flywheel_min_rpm * 2 * math.pi / 60
        return 0.5 * self.flywheel_inertia_kgm2 * omega**2

    @property
    def usable_energy_j(self) -> float:
        return self.initial_energy_j - self.minimum_energy_j


@dataclass
class Generator:
    start_offset_s: float
    phase_rad: float
    sync_initial_offset_rad: float
    breaker_closed: bool = False
    closed_at_s: float | None = None
    power_mw: float = 0.0
    sync_trim_hz: float = 0.0
    sync_ready: bool = False


@dataclass(frozen=True)
class Sample:
    time_s: float
    bus_frequency_hz: float
    flywheel_rpm: float
    flywheel_power_mw: float
    flywheel_energy_mj: float
    generator_power_mw: float
    uncovered_load_mw: float
    bus_frequency_deviation_hz: float
    generator_count_synchronized: int


def wrap_phase(rad: float) -> float:
    return (rad + math.pi) % (2 * math.pi) - math.pi


def simulate(cfg: Config = Config(), duration_s: float = 12.0, dt_s: float = 0.001,
             initial_generator_phases_deg: Iterable[float] = (4.0, -6.0)) -> list[Sample]:
    """Fixed-step transient simulation with explicit rotor and bus energy states."""
    cfg.validate()
    if duration_s <= 0 or dt_s <= 0 or dt_s > 0.01:
        raise ValueError("duration must be positive and dt must be in (0, 10 ms]")
    phases = tuple(initial_generator_phases_deg)
    if len(phases) != cfg.generator_count:
        raise ValueError("initial phase required per generator")
    gens = [Generator(offset, 0.0, math.radians(phase)) for offset, phase in zip(cfg.generator_start_offsets_s, phases)]
    fw_energy = cfg.initial_energy_j
    fw_power = 0.0
    bus_freq = cfg.nominal_hz
    bus_phase = 0.0
    samples: list[Sample] = []
    steps = math.ceil(duration_s / dt_s)
    for n in range(steps + 1):
        t = min(n * dt_s, duration_s)
        gen_power = sum(g.power_mw for g in gens)
        energy_limited = fw_energy > cfg.minimum_energy_j + 1.0
        target_fw_power = min(cfg.flywheel_max_power_mw, max(0.0, cfg.load_mw - gen_power)) if energy_limited else 0.0
        target_fw_power = min(target_fw_power, fw_energy * cfg.converter_efficiency / max(dt_s, 1e-9) / 1e6)
        slew = cfg.flywheel_power_slew_mw_s * dt_s
        fw_power += max(-slew, min(slew, target_fw_power - fw_power))
        fw_power += (target_fw_power - fw_power) * min(1.0, dt_s / cfg.converter_tau_s)
        fw_power = max(0.0, min(cfg.flywheel_max_power_mw, fw_power))
        output_power = gen_power + fw_power
        mismatch = output_power - cfg.load_mw
        dfdt = cfg.nominal_hz / (2 * cfg.bus_inertia_s * cfg.bus_base_mw) * mismatch
        dfdt -= cfg.frequency_damping_mw_hz * (bus_freq - cfg.nominal_hz)
        frequency_dev = bus_freq - cfg.nominal_hz
        samples.append(Sample(t, bus_freq, math.sqrt(2 * fw_energy / cfg.flywheel_inertia_kgm2) * 60 / (2 * math.pi),
                              fw_power, fw_energy / 1e6, gen_power, max(0.0, cfg.load_mw - output_power),
                              frequency_dev, sum(g.breaker_closed for g in gens)))
        if n == steps:
            break
        # Flywheel kinetic-energy equation: dE/dt = -P_electrical / eta.
        fw_energy = max(cfg.minimum_energy_j, fw_energy - fw_power * 1e6 * dt_s / cfg.converter_efficiency)
        bus_freq += dfdt * dt_s
        bus_phase = wrap_phase(bus_phase + 2 * math.pi * bus_freq * dt_s)
        for g in gens:
            newly_sync_ready = False
            elapsed = t - g.start_offset_s
            if elapsed < 0:
                gen_hz = 0.0
                gen_voltage_pu = 0.0
            elif elapsed < cfg.crank_duration_s:
                gen_hz = 0.0
                gen_voltage_pu = 0.0
            else:
                runup = min(1.0, (elapsed - cfg.crank_duration_s) / cfg.runup_duration_s)
                base_hz = cfg.nominal_hz * runup
                if runup >= 1.0:
                    if not g.sync_ready:
                        # Rotor electrical angle at rated speed is initialized
                        # relative to the live bus; the configured offset is
                        # the residual phase error presented to the synchronizer.
                        g.sync_ready = True
                        newly_sync_ready = True
                    phase_error = wrap_phase(g.phase_rad - bus_phase)
                    desired_trim = max(-cfg.max_sync_trim_hz, min(cfg.max_sync_trim_hz,
                                          -math.degrees(phase_error) * cfg.sync_phase_trim_gain / 360.0))
                    g.sync_trim_hz += max(-0.02, min(0.02, desired_trim - g.sync_trim_hz))
                gen_hz = max(0.0, base_hz + g.sync_trim_hz)
                gen_voltage_pu = runup
            if newly_sync_ready:
                g.phase_rad = bus_phase + g.sync_initial_offset_rad - 2 * math.pi * gen_hz * dt_s
            if gen_hz > 0:
                g.phase_rad = wrap_phase(g.phase_rad + 2 * math.pi * gen_hz * dt_s)
            if not g.breaker_closed and elapsed >= cfg.crank_duration_s + cfg.runup_duration_s:
                phase_error_deg = abs(math.degrees(wrap_phase(g.phase_rad - bus_phase)))
                freq_error = abs(gen_hz - bus_freq)
                if (phase_error_deg <= cfg.sync_phase_limit_deg and
                        freq_error <= cfg.sync_frequency_limit_hz and abs(gen_voltage_pu - 1.0) <= 0.05):
                    g.breaker_closed = True
                    g.closed_at_s = t
            if g.breaker_closed:
                assert g.closed_at_s is not None
                pickup = min(1.0, (t - g.closed_at_s) / cfg.generator_ramp_s)
                earlier_power = sum(other.power_mw for other in gens[:gens.index(g)])
                dispatch_target = min(cfg.generator_rating_mw * pickup,
                                      max(0.0, cfg.load_mw - earlier_power))
                power_slew = cfg.generator_rating_mw / cfg.generator_ramp_s * dt_s
                g.power_mw += max(-power_slew, min(power_slew, dispatch_target - g.power_mw))
    return samples


def summarize(samples: list[Sample]) -> dict[str, float]:
    if not samples:
        raise ValueError("samples cannot be empty")
    return {
        "min_bus_frequency_hz": min(s.bus_frequency_hz for s in samples),
        "max_bus_frequency_hz": max(s.bus_frequency_hz for s in samples),
        "min_flywheel_rpm": min(s.flywheel_rpm for s in samples),
        "flywheel_energy_used_mj": samples[0].flywheel_energy_mj - samples[-1].flywheel_energy_mj,
        "max_uncovered_load_mw": max(s.uncovered_load_mw for s in samples),
        "first_generator_sync_s": next((s.time_s for s in samples if s.generator_count_synchronized > 0), math.nan),
        "both_generators_sync_s": next((s.time_s for s in samples if s.generator_count_synchronized == 2), math.nan),
    }
