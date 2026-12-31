"""Aggregate EV charger waveform, PCC harmonic analysis, and tuned LC screening."""
from dataclasses import dataclass
from itertools import product
import math

import numpy as np


@dataclass(frozen=True)
class FleetConfig:
    charger_count: int = 100
    charger_power_kw: float = 30.0
    voltage_ll_v: float = 480.0
    power_factor: float = 0.99
    fundamental_hz: float = 60.0
    switching_hz: float = 19980.0
    interleaving_groups: int = 4
    samples_per_cycle: int = 1024
    cycles: int = 10

    def __post_init__(self):
        if not all(math.isfinite(value) for value in vars(self).values()):
            raise ValueError("fleet and sampling settings must be finite")
        if any(getattr(self, name) != int(getattr(self, name)) for name in
               ("charger_count", "interleaving_groups", "samples_per_cycle", "cycles")):
            raise ValueError("counts must be whole numbers")
        if min(self.charger_count, self.charger_power_kw, self.voltage_ll_v,
               self.power_factor, self.fundamental_hz, self.switching_hz,
               self.interleaving_groups, self.samples_per_cycle, self.cycles) <= 0:
            raise ValueError("fleet and sampling settings must be positive")
        if self.power_factor > 1.0 or self.samples_per_cycle < 2 * 50:
            raise ValueError("power factor must be <= 1 and sampling must resolve harmonic orders")
        sample_rate = self.fundamental_hz * self.samples_per_cycle
        if self.switching_hz >= sample_rate / 2.0:
            raise ValueError("switching frequency must lie below the sampled Nyquist frequency")
        carrier_cycles = self.switching_hz / self.fundamental_hz * self.cycles
        if abs(carrier_cycles - round(carrier_cycles)) > 1e-9:
            raise ValueError("record duration must contain an integer number of carrier cycles")

    @property
    def line_current_per_charger_a(self):
        return self.charger_power_kw * 1000.0 / (
            np.sqrt(3.0) * self.voltage_ll_v * self.power_factor)

    @property
    def maximum_demand_current_a(self):
        return self.charger_count * self.line_current_per_charger_a


@dataclass(frozen=True)
class PCCConfig:
    short_circuit_current_a: float = 100000.0
    nominal_voltage_kv: float = 0.48
    source_resistance_ratio: float = 0.10

    def __post_init__(self):
        if not all(math.isfinite(value) for value in vars(self).values()):
            raise ValueError("PCC settings must be finite")
        if min(self.short_circuit_current_a, self.nominal_voltage_kv) <= 0:
            raise ValueError("PCC ratings must be positive")
        if not 0 <= self.source_resistance_ratio < 1:
            raise ValueError("source R/X ratio must be in [0, 1)")


IEEE519_2022_CURRENT_LIMITS = (
    # Isc/IL upper bounds; order-band %, then TDD % of maximum demand current.
    (20.0, (4.0, 2.0, 1.5, 0.6, 0.3), 5.0),
    (50.0, (7.0, 3.5, 2.5, 1.0, 0.5), 8.0),
    (100.0, (10.0, 4.5, 4.0, 1.5, 0.7), 12.0),
    (1000.0, (12.0, 5.5, 5.0, 2.0, 1.0), 15.0),
    (float("inf"), (15.0, 7.0, 6.0, 2.5, 1.4), 20.0),
)
HARMONIC_BANDS = ((2, 10), (11, 16), (17, 22), (23, 34), (35, 50))


def build_fleet_waveform(config=FleetConfig()):
    """Synthesize balanced single-phase PCC current from interleaved chargers.

    Low-order active-front-end distortion is coherent with the line reference;
    carrier ripple is split across evenly interleaved groups with small deterministic
    amplitude mismatch. All inputs are synthetic and repeatable.
    """
    sample_rate_hz = config.fundamental_hz * config.samples_per_cycle
    sample_count = config.cycles * config.samples_per_cycle
    time_s = np.arange(sample_count, dtype=float) / sample_rate_hz
    omega = 2.0 * np.pi * config.fundamental_hz
    fundamental_peak_a = np.sqrt(2.0) * config.line_current_per_charger_a
    order_fractions = {5: 0.040, 7: 0.030, 11: 0.015, 13: 0.012,
                    17: 0.008, 19: 0.007, 23: 0.004, 25: 0.0035,
                    35: 0.002, 37: 0.0018, 49: 0.001}
    fleet_current_a = np.zeros(sample_count, dtype=float)
    fundamental_current_a = np.zeros(sample_count, dtype=float)
    for charger in range(config.charger_count):
        unit_fundamental = fundamental_peak_a * (1.0 + 0.005 * np.sin(charger * 1.7))
        unit_fundamental_wave = unit_fundamental * np.sin(omega * time_s)
        unit_current = unit_fundamental_wave.copy()
        for order, fraction_rms in order_fractions.items():
            harmonic_peak = np.sqrt(2.0) * config.line_current_per_charger_a * fraction_rms
            unit_current += harmonic_peak * np.sin(order * omega * time_s + 0.13 * order)
        group = charger % config.interleaving_groups
        mismatch = 1.0 + 0.02 * np.cos(charger * 1.31)
        carrier_phase = 2.0 * np.pi * group / config.interleaving_groups
        unit_current += (np.sqrt(2.0) * 2.5 * mismatch
                         * np.sin(2.0 * np.pi * config.switching_hz * time_s + carrier_phase))
        fleet_current_a += unit_current
        fundamental_current_a += unit_fundamental_wave
    return time_s, fleet_current_a, fundamental_current_a


def harmonic_spectrum(current_a, fundamental_hz, sample_rate_hz, maximum_order=50):
    current = np.asarray(current_a, dtype=float)
    if current.ndim != 1 or len(current) < 4 or not np.all(np.isfinite(current)):
        raise ValueError("current waveform must be a finite one-dimensional array")
    if maximum_order * fundamental_hz >= sample_rate_hz / 2.0:
        raise ValueError("requested harmonic range must lie below Nyquist")
    cycles = len(current) * fundamental_hz / sample_rate_hz
    if cycles < 0.5 or abs(cycles - round(cycles)) > 1e-6:
        raise ValueError("record must hold a whole number of fundamental cycles")
    spectrum = np.fft.rfft(current)
    return {order: float(np.sqrt(2.0) * abs(spectrum[order * int(round(cycles))]) / len(current))
            for order in range(1, maximum_order + 1)}


def distortion_metrics(spectrum_a, maximum_demand_current_a):
    if not maximum_demand_current_a > 0:
        raise ValueError("maximum demand current must be positive")
    fundamental = spectrum_a[1]
    distortion = harmonic_rms(spectrum_a)
    return {
        "fundamental_rms_a": fundamental,
        "harmonic_rms_a": distortion,
        "thd_percent": 100.0 * distortion / max(fundamental, 1e-12),
        "tdd_percent": 100.0 * distortion / maximum_demand_current_a,
    }


def ieee519_limits(isc_a, il_a, voltage_kv, generation_equipment=False):
    """Return a current-distortion screening row for IEEE 519-2022 Table 2.

    Applies only to a steady-state installation assessment at the PCC. This
    helper does not implement measurement aggregation/statistics or other tables.
    """
    if not all(math.isfinite(v) and v > 0 for v in (isc_a, il_a, voltage_kv)):
        raise ValueError("Isc, IL, and voltage must be positive")
    ratio = isc_a / il_a
    for upper_bound, order_limits, tdd_limit in IEEE519_2022_CURRENT_LIMITS:
        if ratio < upper_bound:
            selected = order_limits
            selected_tdd = tdd_limit
            break
    if generation_equipment:
        selected_tdd = min(selected_tdd, IEEE519_2022_CURRENT_LIMITS[0][2])
        selected = tuple(min(value, limit) for value, limit in zip(
            selected, IEEE519_2022_CURRENT_LIMITS[0][1]))
    return {"isc_il_ratio": ratio, "order_band_limits_percent_il": selected,
            "tdd_limit_percent": selected_tdd,
            "voltage_range_applicable": 0.12 <= voltage_kv <= 69.0}


def evaluate_current_limits(spectrum_a, il_a, limits):
    """Compare each order and the total with the limits.

    Even orders up to 6 get half the table value; higher even orders get all of
    it. This is the 2022 rule as described in published summaries; the 2014
    edition used a quarter for every even order.
    """
    if not il_a > 0:
        raise ValueError("maximum demand current must be positive")
    individual = {}
    for order in range(2, 51):
        band_index = next(index for index, (low, high) in enumerate(HARMONIC_BANDS)
                          if low <= order <= high)
        limit = limits["order_band_limits_percent_il"][band_index]
        if order in (2, 4, 6):
            limit *= 0.5
        individual[order] = {
            "current_a": spectrum_a.get(order, 0.0),
            "percent_il": 100.0 * spectrum_a.get(order, 0.0) / il_a,
            "limit_percent_il": limit,
            "pass": bool(100.0 * spectrum_a.get(order, 0.0) / il_a <= limit),
        }
    tdd_percent = 100.0 * harmonic_rms(spectrum_a) / il_a
    return {"tdd_percent": float(tdd_percent),
            "tdd_limit_percent": limits["tdd_limit_percent"],
            "tdd_pass": bool(tdd_percent <= limits["tdd_limit_percent"]),
            "individual": individual,
            "all_individual_pass": bool(all(row["pass"] for row in individual.values()))}


@dataclass(frozen=True)
class FilterDesign:
    """Series L-C-R branch from each phase to neutral, one for all chargers."""
    tuned_order: float
    kvar: float
    voltage_ll_v: float
    fundamental_hz: float
    quality_factor: float = 30.0

    @property
    def capacitance_f(self):
        return self.kvar * 1000.0 / (self.voltage_ll_v ** 2 * 2.0 * np.pi * self.fundamental_hz)

    @property
    def inductance_h(self):
        return 1.0 / ((self.tuned_order * 2.0 * np.pi * self.fundamental_hz) ** 2 * self.capacitance_f)

    @property
    def resistance_ohm(self):
        return self.tuned_order * 2.0 * np.pi * self.fundamental_hz * self.inductance_h / self.quality_factor

    @property
    def supplied_kvar(self):
        """Reactive power at the fundamental; the inductor raises it above the capacitor rating."""
        return self.kvar * self.tuned_order ** 2 / (self.tuned_order ** 2 - 1.0)


def source_current_share(order, design, short_circuit_current_a, source_resistance_ratio=0.10,
                         capacitance_error=0.0):
    """Part of the chargers' harmonic current that still reaches the grid. Above 1 is amplification."""
    omega = 2.0 * np.pi * design.fundamental_hz * np.asarray(order, dtype=float)
    source_z = design.voltage_ll_v / np.sqrt(3.0) / short_circuit_current_a
    source = source_z * (source_resistance_ratio + 1j * np.asarray(order) * np.sqrt(1.0 - source_resistance_ratio ** 2))
    capacitance = design.capacitance_f * (1.0 + capacitance_error)
    branch = design.resistance_ohm + 1j * (omega * design.inductance_h - 1.0 / (omega * capacitance))
    return np.abs(branch / (source + branch))


def apply_filter(spectrum_a, design, short_circuit_current_a, source_resistance_ratio=0.10, capacitance_error=0.0):
    """Harmonic currents that reach the grid with the filter connected."""
    return {order: current if order == 1 else float(current * source_current_share(
                order, design, short_circuit_current_a, source_resistance_ratio, capacitance_error))
            for order, current in spectrum_a.items()}


def harmonic_rms(spectrum_a):
    return float(np.sqrt(sum(value * value for order, value in spectrum_a.items() if 2 <= order <= 50)))


# Capacitors arrive off value and lose capacitance with age; the grid's strength changes with switching.
CAPACITANCE_ERRORS = (-0.20, -0.10, 0.0, 0.10)
GRID_STRENGTHS = (0.5, 1.0, 2.0)


def worst_case_rms(spectrum_a, design, short_circuit_current_a, source_resistance_ratio=0.10):
    """Largest total harmonic current over the capacitor errors and grid strengths above."""
    return max(harmonic_rms(apply_filter(spectrum_a, design, strength * short_circuit_current_a,
                                         source_resistance_ratio, error))
               for error, strength in product(CAPACITANCE_ERRORS, GRID_STRENGTHS))


def size_shunt_filter(spectrum_a, voltage_ll_v, fundamental_hz, short_circuit_current_a,
                      maximum_kvar=600.0, source_resistance_ratio=0.10):
    """Search tuned order and size for the smallest worst-case harmonic current."""
    if maximum_kvar < 50.0:
        raise ValueError("maximum_kvar must be at least 50")
    designs = [FilterDesign(float(order), float(kvar), voltage_ll_v, fundamental_hz)
               for kvar in np.arange(50.0, maximum_kvar + 0.1, 50.0)
               for order in np.arange(3.6, 5.21, 0.1).round(1)]
    # A slight cost per kvar breaks close ties toward a smaller capacitor bank.
    return min(designs, key=lambda d: worst_case_rms(spectrum_a, d, short_circuit_current_a, source_resistance_ratio)
               + d.kvar * 1e-4)
