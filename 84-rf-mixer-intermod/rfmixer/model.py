from __future__ import annotations

from dataclasses import dataclass
import math

DEFAULT_COEFFICIENTS = (0.0, 1.0, 0.08, 0.025, 0.010, 0.0030, 0.0010, 0.00030)


@dataclass(frozen=True)
class Config:
    rf_hz: float = 2.45e9
    lo_hz: float = 2.40e9
    rf_vpeak_v: float = 0.02
    lo_vpeak_v: float = 0.50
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
        if self.frequency_tolerance_hz > 1e-6 * min(self.rf_hz, self.lo_hz):
            raise ValueError("grouping tolerance is so wide that it would merge separate tones")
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
    wanted_voltage_v: float = 0.0
    interference_voltage_v: float = 0.0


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


def _spectrum(cfg: Config) -> dict[tuple[int, int], dict[int, float]]:
    """Coefficient of each m*fRF + n*fLO term, kept separately for each polynomial order."""
    base = {(1, 0): cfg.rf_vpeak_v / 2, (-1, 0): cfg.rf_vpeak_v / 2,
            (0, 1): cfg.lo_vpeak_v / 2, (0, -1): cfg.lo_vpeak_v / 2}
    base = {key: value for key, value in base.items() if value}
    terms: dict[tuple[int, int], dict[int, float]] = {}
    if cfg.coefficients_v_per_v_order[0]:
        terms[0, 0] = {0: cfg.coefficients_v_per_v_order[0]}
    power = base
    for order in range(1, 8):
        if order > 1:
            power = _convolve(power, base)
        coefficient = cfg.coefficients_v_per_v_order[order]
        if coefficient:
            for key, value in power.items():
                terms.setdefault(key, {})[order] = coefficient * value
    return terms


def products(cfg: Config = Config()) -> list[Product]:
    """Expand y = sum(a_k * x**k) exactly for two cosine inputs.

    Terms that land on the same frequency are added with their signs. At the
    wanted IF, anything except fRF - fLO is interference, and is also reported
    separately, because no filter can remove it.
    """
    cfg.validate()
    lines = []
    for (m, n), orders in _spectrum(cfg).items():
        frequency = m * cfg.rf_hz + n * cfg.lo_hz
        if frequency >= -cfg.frequency_tolerance_hz:  # the rest is the mirrored half of a real signal
            lines.append((max(0.0, frequency), m, n, orders))
    lines.sort()
    groups: list[list[tuple[float, int, int, dict[int, float]]]] = []
    for line in lines:
        if groups and line[0] - groups[-1][0][0] <= cfg.frequency_tolerance_hz:
            groups[-1].append(line)
        else:
            groups.append([line])
    result = []
    for group in groups:
        frequency = 0.0 if group[0][0] <= cfg.frequency_tolerance_hz else sum(g[0] for g in group) / len(group)
        sides = 1.0 if frequency == 0 else 2.0
        level = lambda chosen: sides * abs(sum(sum(orders.values()) for _, _, _, orders in chosen))
        desired = abs(frequency - cfg.desired_if_hz) <= 2 * cfg.frequency_tolerance_hz
        wanted = [g for g in group if desired and abs(g[1]) == abs(g[2]) == 1 and g[1] == -g[2]]
        others = [g for g in group if g not in wanted]
        peak = level(group)
        if peak <= 1e-12 * sides * sum(abs(v) for _, _, _, orders in group for v in orders.values()):
            continue  # no signal, or the terms cancel
        in_band = cfg.if_low_hz <= frequency <= cfg.if_high_hz
        result.append(Product(
            frequency, peak, 20.0 * math.log10(peak),
            tuple(sorted({order for _, _, _, orders in group for order in orders})),
            tuple(sorted(_term_label(m, n) if (m, n) != (0, 0) else "DC" for _, m, n, _ in group)),
            in_band, desired, in_band and not desired,
            level(wanted) if desired else 0.0, level(others) if desired else 0.0))
    return result


@dataclass(frozen=True)
class Response:
    input_hz: float
    mixing_term: str
    relative_to_wanted_db: float
    is_image: bool


def unwanted_inputs(cfg: Config = Config()) -> list[Response]:
    """Other input frequencies that would also come out at the wanted IF.

    Each is given the same input level as the wanted signal. The mixer itself
    cannot tell them apart; a filter in front of it has to remove them.
    """
    cfg.validate()
    target = cfg.desired_if_hz
    if target <= cfg.frequency_tolerance_hz:
        return []  # the output is at zero frequency: there is no separate image
    terms = {key: 2.0 * abs(sum(orders.values())) for key, orders in _spectrum(cfg).items()}
    wanted = terms.get((1, -1), 0.0)
    if wanted == 0:
        return []
    found = []
    for (m, n), level in terms.items():
        if m < 1 or level <= 1e-12 * wanted:
            continue
        for sign in (1, -1):
            frequency = (sign * target - n * cfg.lo_hz) / m
            if frequency > cfg.frequency_tolerance_hz and abs(frequency - cfg.rf_hz) > cfg.frequency_tolerance_hz:
                label = _term_label(m, n).replace("fRF", "fIN")
                found.append(Response(frequency, label, 20.0 * math.log10(level / wanted), (m, n) == (1, -1)))
    return sorted(found, key=lambda item: -item.relative_to_wanted_db)


def summary(cfg: Config = Config()) -> dict[str, object]:
    lines = products(cfg)
    band_spurs = [p for p in lines if p.in_band_spur]
    wanted = next((p for p in lines if p.desired_if), None)
    hidden = wanted.interference_voltage_v if wanted else 0.0
    real_if = wanted.wanted_voltage_v if wanted else 0.0
    image = next((u for u in unwanted_inputs(cfg) if u.is_image), None)
    warnings = []
    if hidden > 0:
        level = f"{20 * math.log10(real_if / hidden):.1f} dB below it" if real_if else "with no wanted signal present"
        warnings.append(f"unwanted products land exactly on the wanted IF, {level}; no filter can separate them")
    if wanted and not wanted.in_if_band:
        warnings.append("the wanted IF is outside the IF band")
    if real_if == 0:
        warnings.append("there is no wanted IF signal")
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
        "lines_inside_if_band": sum(p.in_if_band for p in lines),
        "spurs_inside_if_band": len(band_spurs),
        "strongest_in_band_spur_dbv_peak": max((p.peak_dbv for p in band_spurs), default=None),
        "wanted_if_dbv_peak": 20 * math.log10(real_if) if real_if else None,
        "interference_on_wanted_if_dbv_peak": 20 * math.log10(hidden) if hidden else None,
        "image_input_hz": image.input_hz if image else None,
        "warnings": warnings,
    }
