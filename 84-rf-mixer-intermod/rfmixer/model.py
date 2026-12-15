from __future__ import annotations

from dataclasses import dataclass
import cmath
import math

DEFAULT_COEFFICIENTS = (0.0, 1.0, 0.08, 0.025, 0.010, 0.0030, 0.0010, 0.00030)


@dataclass(frozen=True)
class Config:
    rf_hz: float = 2.45e9
    lo_hz: float = 2.40e9
    rf_vpeak_v: float = 0.20
    lo_vpeak_v: float = 0.20
    if_low_hz: float = 40e6
    if_high_hz: float = 160e6
    coefficients_v_per_v_order: tuple[float, ...] = DEFAULT_COEFFICIENTS
    frequency_tolerance_hz: float = 1e-3

    def validate(self) -> None:
        scalars = (self.rf_hz, self.lo_hz, self.rf_vpeak_v, self.lo_vpeak_v,
                   self.if_low_hz, self.if_high_hz, self.frequency_tolerance_hz)
        if not all(math.isfinite(x) for x in scalars + tuple(self.coefficients_v_per_v_order)):
            raise ValueError("frequencies, amplitudes, coefficients, and tolerance must be finite")
        if self.rf_hz <= 0 or self.lo_hz <= 0 or self.rf_vpeak_v < 0 or self.lo_vpeak_v < 0:
            raise ValueError("RF/LO frequencies must be positive and input amplitudes nonnegative")
        if self.if_low_hz < 0 or self.if_high_hz < self.if_low_hz or self.frequency_tolerance_hz <= 0:
            raise ValueError("invalid IF band or frequency grouping tolerance")
        if len(self.coefficients_v_per_v_order) != 8:
            raise ValueError("provide polynomial coefficients a0 through a7")

    @property
    def desired_if_hz(self) -> float:
        return abs(self.rf_hz - self.lo_hz)


@dataclass(frozen=True)
class Product:
    frequency_hz: float
    peak_voltage_v: float
    peak_dbv: float
    orders: tuple[int, ...]
    mixing_terms: tuple[str, ...]
    in_if_band: bool
    desired_if: bool
    in_band_spur: bool


def _term_label(m: int, n: int) -> str:
    pieces = []
    for coefficient, name in ((m, "fRF"), (n, "fLO")):
        if coefficient == 0:
            continue
        magnitude = abs(coefficient)
        atom = name if magnitude == 1 else f"{magnitude}*{name}"
        if not pieces:
            pieces.append(("-" if coefficient < 0 else "") + atom)
        else:
            pieces.append((" - " if coefficient < 0 else " + ") + atom)
    return "".join(pieces) if pieces else "DC"


def _convolve(left: dict[tuple[int, int], complex],
              right: dict[tuple[int, int], complex]) -> dict[tuple[int, int], complex]:
    out: dict[tuple[int, int], complex] = {}
    for (lm, ln), lv in left.items():
        for (rm, rn), rv in right.items():
            key = (lm + rm, ln + rn)
            out[key] = out.get(key, 0j) + lv * rv
    return out


def products(cfg: Config = Config()) -> list[Product]:
    """Expand y = sum(a_k * x**k) analytically for two cosine inputs.

    Frequencies are grouped by their physical absolute frequency. The polynomial
    coefficients and input phases are real and zero-reference; no device fitting
    or dynamic memory effects are implied.
    """
    cfg.validate()
    base = {
        (1, 0): complex(cfg.rf_vpeak_v / 2),
        (-1, 0): complex(cfg.rf_vpeak_v / 2),
        (0, 1): complex(cfg.lo_vpeak_v / 2),
        (0, -1): complex(cfg.lo_vpeak_v / 2),
    }
    spectrum = base
    grouped: dict[int, dict[str, object]] = {}
    if cfg.coefficients_v_per_v_order[0] != 0:
        grouped[0] = {"frequency_sum": 0.0, "count": 1,
                      "coefficient": complex(cfg.coefficients_v_per_v_order[0]),
                      "orders": {0}, "terms": {"DC offset"}}
    for order in range(1, 8):
        if order > 1:
            spectrum = _convolve(spectrum, base)
        coefficient = cfg.coefficients_v_per_v_order[order]
        if coefficient == 0:
            continue
        for (m, n), value in spectrum.items():
            signed_frequency = m * cfg.rf_hz + n * cfg.lo_hz
            if signed_frequency < -cfg.frequency_tolerance_hz:
                continue  # conjugate negative-frequency coefficient
            is_dc = abs(signed_frequency) <= cfg.frequency_tolerance_hz
            frequency = 0.0 if is_dc else signed_frequency
            key = 0 if is_dc else round(frequency / cfg.frequency_tolerance_hz)
            record = grouped.setdefault(key, {"frequency_sum": 0.0, "count": 0, "coefficient": 0j,
                                                "orders": set(), "terms": set()})
            record["frequency_sum"] = float(record["frequency_sum"]) + frequency
            record["count"] = int(record["count"]) + 1
            record["coefficient"] = complex(record["coefficient"]) + coefficient * value
            record["orders"].add(order)
            record["terms"].add(_term_label(m, n))
    result = []
    for record in grouped.values():
        freq = float(record["frequency_sum"]) / max(int(record["count"]), 1)
        coefficient = complex(record["coefficient"])
        peak = abs(coefficient) if freq == 0 else 2.0 * abs(coefficient)
        in_band = cfg.if_low_hz <= freq <= cfg.if_high_hz
        desired = math.isclose(freq, cfg.desired_if_hz, rel_tol=0.0, abs_tol=cfg.frequency_tolerance_hz)
        dbv = 20.0 * math.log10(max(peak, 1e-30))
        result.append(Product(freq, peak, dbv, tuple(sorted(record["orders"])),
                              tuple(sorted(record["terms"])), in_band, desired, in_band and not desired))
    return sorted(result, key=lambda p: p.frequency_hz)


def summary(cfg: Config = Config()) -> dict[str, float | int]:
    lines = products(cfg)
    band_spurs = [p for p in lines if p.in_band_spur]
    if_lines = [p for p in lines if p.in_if_band]
    return {
        "rf_hz": cfg.rf_hz,
        "lo_hz": cfg.lo_hz,
        "desired_if_hz": cfg.desired_if_hz,
        "if_low_hz": cfg.if_low_hz,
        "if_high_hz": cfg.if_high_hz,
        "rf_input_vpeak_v": cfg.rf_vpeak_v,
        "lo_input_vpeak_v": cfg.lo_vpeak_v,
        "polynomial_order_max": 7,
        "unique_spectral_lines_including_dc": len(lines),
        "positive_frequency_lines": sum(p.frequency_hz > 0 for p in lines),
        "lines_inside_if_band": len(if_lines),
        "spurs_inside_if_band": len(band_spurs),
        "strongest_in_band_spur_dbv_peak": max((p.peak_dbv for p in band_spurs), default=-300.0),
        "desired_if_line_found": int(any(p.desired_if for p in lines)),
    }
