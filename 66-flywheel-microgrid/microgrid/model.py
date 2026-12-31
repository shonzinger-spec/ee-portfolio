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
    flywheel_recharge_mw: float = 0.4
    converter_efficiency: float = 0.94
    converter_tau_s: float = 0.025
    flywheel_power_slew_mw_s: float = 100.0
    flywheel_frequency_gain_mw_hz: float = 2.0  # extra power per hertz of frequency error
    load_damping_mw_hz: float = 0.05            # load falls slightly as frequency falls
    bus_trip_hz: float = 3.0                    # protection opens this far from nominal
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
    sync_trim_slew_hz_s: float = 1.0

    def validate(self) -> None:
        numbers = {k: v for k, v in vars(self).items() if k != "generator_start_offsets_s"}
        if not all(math.isfinite(v) for v in (*numbers.values(), *self.generator_start_offsets_s)):
            raise ValueError("every setting must be a finite number")
        may_be_zero = ("flywheel_min_rpm", "flywheel_recharge_mw", "flywheel_frequency_gain_mw_hz",
                       "load_damping_mw_hz", "crank_duration_s", "generator_count")
        for name, value in numbers.items():
            if value < 0 or (value == 0 and name not in may_be_zero):
                raise ValueError(f"{name} must be positive")
        if self.flywheel_initial_rpm <= self.flywheel_min_rpm:
            raise ValueError("initial flywheel speed must be above its minimum")
        if self.converter_efficiency > 1:
            raise ValueError("converter efficiency must be in (0, 1]")
        if self.generator_count != int(self.generator_count) or len(self.generator_start_offsets_s) != self.generator_count:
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
    phase_at_rated_speed_rad: float
    phase_error_rad: float = 0.0
    at_speed: bool = False
    trim_hz: float = 0.0
    closed_at_s: float | None = None
    power_mw: float = 0.0


@dataclass(frozen=True)
class Sample:
    time_s: float
    bus_frequency_hz: float  # zero once protection has opened the bus
    flywheel_rpm: float
    flywheel_power_mw: float  # negative while recharging
    flywheel_energy_mj: float
    generator_power_mw: float
    uncovered_load_mw: float
    bus_frequency_deviation_hz: float
    generator_count_synchronized: int


def wrap_phase(rad: float) -> float:
    return (rad + math.pi) % (2 * math.pi) - math.pi


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def simulate(cfg: Config = Config(), duration_s: float = 40.0, dt_s: float = 0.001,
             initial_generator_phases_deg: Iterable[float] = (4.0, -6.0)) -> list[Sample]:
    """Fixed-step simulation from the instant the utility supply is lost."""
    cfg.validate()
    if not (0 < duration_s < math.inf and 0 < dt_s <= 0.01):
        raise ValueError("duration must be positive and dt must be in (0, 10 ms]")
    phases = tuple(initial_generator_phases_deg)
    if len(phases) != cfg.generator_count or not all(math.isfinite(p) for p in phases):
        raise ValueError("one finite initial phase is required per generator")
    gens = [Generator(offset, wrap_phase(math.radians(phase)))
            for offset, phase in zip(cfg.generator_start_offsets_s, phases)]
    energy = cfg.initial_energy_j
    fw_power = 0.0
    bus_hz = cfg.nominal_hz
    live = True
    samples: list[Sample] = []
    steps = math.ceil(duration_s / dt_s - 1e-9)
    for n in range(steps + 1):
        t = n * dt_s
        gen_power = sum(g.power_mw for g in gens)
        served = gen_power + fw_power if live else 0.0
        samples.append(Sample(t, bus_hz if live else 0.0,
                              math.sqrt(2 * energy / cfg.flywheel_inertia_kgm2) * 60 / (2 * math.pi),
                              fw_power, energy / 1e6, gen_power, clamp(cfg.load_mw - served, 0.0, cfg.load_mw),
                              (bus_hz if live else 0.0) - cfg.nominal_hz,
                              sum(g.closed_at_s is not None for g in gens) if live else 0))
        if n == steps:
            break
        if not live:
            continue

        # Bus: surplus power speeds it up. Load falls slightly with frequency.
        deviation = bus_hz - cfg.nominal_hz
        surplus = gen_power + fw_power - cfg.load_mw - cfg.load_damping_mw_hz * deviation
        next_hz = bus_hz + cfg.nominal_hz / (2 * cfg.bus_inertia_s * cfg.bus_base_mw) * surplus * dt_s

        # Rotor energy: the converter loses power in both directions.
        eta = cfg.converter_efficiency
        energy -= 1e6 * dt_s * (fw_power / eta if fw_power > 0 else fw_power * eta)
        energy = max(energy, cfg.minimum_energy_j)

        # Generators: crank, run up, match the bus, close, then pick up load in priority order.
        recharge = min(cfg.flywheel_recharge_mw, max(0.0, cfg.initial_energy_j - energy) / 1e6)
        wanted = cfg.load_mw + (recharge if any(g.closed_at_s is not None for g in gens) else 0.0)
        for g in gens:
            if g.closed_at_s is not None:  # locked to the bus
                pickup = min(1.0, (t - g.closed_at_s) / cfg.generator_ramp_s)
                slew = cfg.generator_rating_mw / cfg.generator_ramp_s * dt_s
                target = clamp(wanted, 0.0, cfg.generator_rating_mw * pickup)
                g.power_mw += clamp(target - g.power_mw, -slew, slew)
                wanted -= target
            elif t - g.start_offset_s >= cfg.crank_duration_s + cfg.runup_duration_s - 1e-9:
                if not g.at_speed:
                    # The angle reached at rated speed depends on the start, so it is an input.
                    g.at_speed, g.phase_error_rad = True, g.phase_at_rated_speed_rad
                # Both angles are taken at the same instant. The governor follows the bus
                # frequency plus a trim that turns the phase error toward zero.
                error_deg = math.degrees(g.phase_error_rad)
                trim = clamp(-error_deg / 360 * cfg.sync_phase_trim_gain, -cfg.max_sync_trim_hz, cfg.max_sync_trim_hz)
                slew = cfg.sync_trim_slew_hz_s * dt_s
                g.trim_hz += clamp(trim - g.trim_hz, -slew, slew)
                if abs(error_deg) <= cfg.sync_phase_limit_deg and abs(g.trim_hz) <= cfg.sync_frequency_limit_hz:
                    g.closed_at_s = t + dt_s
                g.phase_error_rad = wrap_phase(g.phase_error_rad + 2 * math.pi * g.trim_hz * dt_s)

        # Flywheel: cover what the generators do not, hold frequency, recharge from any spare.
        gen_power = sum(g.power_mw for g in gens)
        target = cfg.load_mw - gen_power + cfg.flywheel_frequency_gain_mw_hz * (cfg.nominal_hz - bus_hz)
        target = clamp(target, -recharge, cfg.flywheel_max_power_mw)
        slew = cfg.flywheel_power_slew_mw_s * dt_s
        fw_power += clamp((target - fw_power) * (1 - math.exp(-dt_s / cfg.converter_tau_s)), -slew, slew)
        fw_power = min(fw_power, (energy - cfg.minimum_energy_j) * eta / dt_s / 1e6)

        bus_hz = next_hz
        if abs(bus_hz - cfg.nominal_hz) >= cfg.bus_trip_hz:
            live, fw_power = False, 0.0
            for g in gens:
                g.power_mw = 0.0
    return samples


def summarize(samples: list[Sample]) -> dict[str, float]:
    if not samples:
        raise ValueError("samples cannot be empty")
    live = [s for s in samples if s.bus_frequency_hz > 0]
    count = max(s.generator_count_synchronized for s in samples)
    first = samples[0].flywheel_energy_mj

    def when(found) -> float:
        return next((s.time_s for s in samples if found(s)), math.nan)

    return {
        "min_bus_frequency_hz": min(s.bus_frequency_hz for s in live),
        "max_bus_frequency_hz": max(s.bus_frequency_hz for s in live),
        "final_bus_frequency_hz": samples[-1].bus_frequency_hz,
        "bus_trip_time_s": when(lambda s: s.bus_frequency_hz == 0),
        "min_flywheel_rpm": min(s.flywheel_rpm for s in samples),
        "final_flywheel_rpm": samples[-1].flywheel_rpm,
        "flywheel_energy_used_mj": first - min(s.flywheel_energy_mj for s in samples),
        "max_uncovered_load_mw": max(s.uncovered_load_mw for s in samples),
        "generators_synchronized": count,
        "first_generator_sync_s": when(lambda s: s.generator_count_synchronized >= 1),
        "second_generator_sync_s": when(lambda s: s.generator_count_synchronized >= 2),
    }
