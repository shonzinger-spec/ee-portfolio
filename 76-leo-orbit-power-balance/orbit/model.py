from __future__ import annotations

from dataclasses import dataclass, fields, replace
import math

EARTH_MU_M3_S2 = 3.986004418e14
EARTH_RADIUS_M = 6_378_136.6
SOLAR_CONSTANT_W_M2 = 1361.0
J2 = 1.08263e-3  # Earth's bulge at the equator, which slowly turns the orbit
SUN_DEG_PER_DAY = 360 / 365.2422


@dataclass(frozen=True)
class Config:
    altitude_km: float = 550.0
    inclination_deg: float = 51.6
    raan_deg: float = 0.0
    sun_declination_deg: float = 0.0
    sun_right_ascension_deg: float = 0.0
    plane_drift: bool = True
    duration_days: float = 7.0
    dt_s: float = 10.0
    solar_array_area_m2: float = 3.4
    array_efficiency: float = 0.29
    array_degradation: float = 0.08
    solar_distance_au: float = 1.0
    panel_incidence_cosine: float = 0.92
    payload_base_w: float = 650.0
    communications_extra_w: float = 350.0
    communications_duration_s: float = 600.0
    battery_capacity_wh: float = 1600.0
    initial_soc: float = 0.80
    minimum_soc: float = 0.15
    maximum_soc: float = 0.98
    maximum_charge_w: float = 800.0
    maximum_discharge_w: float = 800.0
    charge_efficiency: float = 0.94
    discharge_efficiency: float = 0.92

    def validate(self) -> None:
        for item in fields(self):
            if not math.isfinite(getattr(self, item.name)):
                raise ValueError(f"{item.name} must be a finite number")
        for name in ("altitude_km", "duration_days", "dt_s", "solar_array_area_m2", "solar_distance_au",
                     "battery_capacity_wh", "maximum_charge_w", "maximum_discharge_w"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        for name in ("payload_base_w", "communications_extra_w", "communications_duration_s"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must not be negative")
        if not 0 < self.array_efficiency <= 1 or not 0 <= self.array_degradation < 1:
            raise ValueError("invalid solar efficiency or degradation")
        if not 0 <= self.panel_incidence_cosine <= 1:
            raise ValueError("panel incidence cosine must be in [0, 1]")
        if not 0 <= self.minimum_soc < self.initial_soc <= self.maximum_soc <= 1:
            raise ValueError("SOC must satisfy 0 <= minimum < initial <= maximum <= 1")
        if not 0 < self.charge_efficiency <= 1 or not 0 < self.discharge_efficiency <= 1:
            raise ValueError("battery efficiencies must be in (0, 1]")
        if not math.isclose(round(self.duration_days * 86400 / self.dt_s) * self.dt_s,
                            self.duration_days * 86400, abs_tol=1e-6):
            raise ValueError("duration must be an integer multiple of dt")

    @property
    def orbit_radius_m(self) -> float:
        return EARTH_RADIUS_M + self.altitude_km * 1000

    @property
    def orbit_period_s(self) -> float:
        return 2 * math.pi * math.sqrt(self.orbit_radius_m**3 / EARTH_MU_M3_S2)

    @property
    def node_drift_deg_per_day(self) -> float:
        """How fast Earth's equatorial bulge turns the orbit plane."""
        orbits_per_day = 86400 / self.orbit_period_s
        return (-1.5 * J2 * (EARTH_RADIUS_M / self.orbit_radius_m) ** 2
                * math.cos(math.radians(self.inclination_deg)) * 360 * orbits_per_day)

    def beta_at(self, time_s: float) -> float:
        """Angle between the Sun and the orbit plane, in degrees."""
        days = time_s / 86400 if self.plane_drift else 0.0
        i = math.radians(self.inclination_deg)
        dec = math.radians(self.sun_declination_deg)
        delta_ra = math.radians(self.raan_deg - self.sun_right_ascension_deg
                                + (self.node_drift_deg_per_day - SUN_DEG_PER_DAY) * days)
        sin_beta = math.sin(i) * math.cos(dec) * math.sin(delta_ra) + math.cos(i) * math.sin(dec)
        return math.degrees(math.asin(max(-1.0, min(1.0, sin_beta))))

    def eclipse_half_angle_at(self, time_s: float) -> float:
        ratio = EARTH_RADIUS_M / self.orbit_radius_m
        denom = math.cos(math.radians(self.beta_at(time_s)))
        threshold = math.sqrt(max(0.0, 1 - ratio**2))
        if denom <= threshold:
            return 0.0
        return math.acos(max(-1.0, min(1.0, threshold / denom)))

    @property
    def beta_angle_deg(self) -> float:
        return self.beta_at(0.0)

    @property
    def eclipse_half_angle_rad(self) -> float:
        return self.eclipse_half_angle_at(0.0)

    @property
    def eclipse_duration_s(self) -> float:
        return self.orbit_period_s * self.eclipse_half_angle_rad / math.pi

    @property
    def sunlit_duration_s(self) -> float:
        return self.orbit_period_s - self.eclipse_duration_s


@dataclass(frozen=True)
class Sample:
    time_h: float
    orbit_number: int
    orbit_phase_deg: float
    in_eclipse: bool
    solar_power_w: float
    load_power_w: float
    battery_power_w: float
    soc: float
    unserved_load_w: float
    charge_energy_wh: float
    discharge_energy_wh: float


def _orbit_half_angle(orbit: int, cfg: Config) -> float:
    """Shadow half-angle of one orbit, taken at the middle of that orbit."""
    return cfg.eclipse_half_angle_at((orbit + 0.5) * cfg.orbit_period_s)


def is_eclipse(time_s: float, cfg: Config) -> bool:
    orbit = math.floor(time_s / cfg.orbit_period_s)
    half = _orbit_half_angle(orbit, cfg)
    phase = 2 * math.pi * (time_s / cfg.orbit_period_s - orbit)
    return half > 0 and abs(phase - math.pi) <= half


def solar_power_w(time_s: float, cfg: Config) -> float:
    if is_eclipse(time_s, cfg):
        return 0.0
    return (SOLAR_CONSTANT_W_M2 / cfg.solar_distance_au**2 * cfg.solar_array_area_m2 *
            cfg.array_efficiency * (1 - cfg.array_degradation) * cfg.panel_incidence_cosine)


def load_power_w(time_s: float, cfg: Config) -> float:
    phase = time_s % cfg.orbit_period_s
    return cfg.payload_base_w + (cfg.communications_extra_w if phase < cfg.communications_duration_s else 0.0)


def _change_times(orbit: int, cfg: Config) -> list[float]:
    """Moments in one orbit when sunlight or load switches, in seconds from its start."""
    period = cfg.orbit_period_s
    half = _orbit_half_angle(orbit, cfg) * period / (2 * math.pi)
    times = [min(cfg.communications_duration_s, period), period]
    if half > 0:
        times += [period / 2 - half, period / 2 + half]
    return sorted(times)


def _flow(energy_wh: float, net_w: float, seconds: float, cfg: Config) -> tuple[float, float, float, float]:
    """Battery energy afterwards, battery power, load not served, solar power not used."""
    hours = seconds / 3600
    if net_w >= 0:
        room = max(0.0, cfg.battery_capacity_wh * cfg.maximum_soc - energy_wh)
        accepted = min(net_w, cfg.maximum_charge_w, room / (cfg.charge_efficiency * hours))
        return energy_wh + accepted * cfg.charge_efficiency * hours, -accepted, 0.0, net_w - accepted
    stored = max(0.0, energy_wh - cfg.battery_capacity_wh * cfg.minimum_soc)
    delivered = min(-net_w, cfg.maximum_discharge_w, stored * cfg.discharge_efficiency / hours)
    return energy_wh - delivered * hours / cfg.discharge_efficiency, delivered, -net_w - delivered, 0.0


def orbit_margin_wh(cfg: Config = Config(), time_s: float = 0.0) -> float:
    """Energy the battery would gain over one orbit if it never became full or empty.

    Negative means that each orbit leaves it lower than the one before.
    """
    cfg.validate()
    orbit = math.floor(time_s / cfg.orbit_period_s)
    gained, start = 0.0, 0.0
    for end in _change_times(orbit, cfg):
        if end > start:
            middle = orbit * cfg.orbit_period_s + (start + end) / 2
            net = solar_power_w(middle, cfg) - load_power_w(middle, cfg)
            if net >= 0:
                gained += min(net, cfg.maximum_charge_w) * cfg.charge_efficiency * (end - start) / 3600
            else:
                gained += net / cfg.discharge_efficiency * (end - start) / 3600
        start = end
    return gained


def break_even_array_m2(cfg: Config = Config()) -> float | None:
    """Smallest array that refills the battery in the first orbit's geometry."""
    low, high = 0.0, 1000.0
    if orbit_margin_wh(replace(cfg, solar_array_area_m2=high)) < 0:
        return None  # the battery charge limit, not the array, is too small
    for _ in range(60):
        middle = (low + high) / 2
        if orbit_margin_wh(replace(cfg, solar_array_area_m2=middle)) < 0:
            low = middle
        else:
            high = middle
    return high


def simulate(cfg: Config = Config(), sample_interval_s: float = 60.0,
             orbits: list[dict[str, float]] | None = None) -> tuple[list[Sample], dict[str, float]]:
    """Step through the mission. Each row holds the charge at that time and the powers that follow.

    Steps are split wherever sunlight or load switches, so the answer does not depend on dt.
    If a list is passed as `orbits`, one record per orbit is added to it.
    """
    cfg.validate()
    if not math.isfinite(sample_interval_s) or sample_interval_s <= 0:
        raise ValueError("sample interval must be positive")
    period = cfg.orbit_period_s
    total_steps = round(cfg.duration_days * 86400 / cfg.dt_s)
    sample_every = max(1, round(sample_interval_s / cfg.dt_s))
    energy_wh = cfg.battery_capacity_wh * cfg.initial_soc
    charge_wh = discharge_wh = unserved_wh = unused_wh = 0.0
    first_unserved_h = None
    samples: list[Sample] = []
    table: list[dict[str, float]] = []
    min_soc = max_soc = cfg.initial_soc

    def record(t: float, battery: float, unserved: float) -> None:
        orbit = math.floor(t / period)
        samples.append(Sample(t / 3600, orbit, 360 * (t / period - orbit), is_eclipse(t, cfg),
                              solar_power_w(t, cfg), load_power_w(t, cfg), battery,
                              energy_wh / cfg.battery_capacity_wh, unserved, charge_wh, discharge_wh))

    orbit, changes = -1, []
    for n in range(total_steps):
        t, end = n * cfg.dt_s, (n + 1) * cfg.dt_s
        first = True
        while end - t > 1e-9:
            while not changes:
                orbit += 1
                changes = [orbit * period + c for c in _change_times(orbit, cfg)]
                table.append({"orbit": orbit, "beta_deg": cfg.beta_at((orbit + 0.5) * period),
                              "eclipse_min": period * _orbit_half_angle(orbit, cfg) / math.pi / 60,
                              "start_soc": energy_wh / cfg.battery_capacity_wh, "minimum_soc": 1.0,
                              "end_soc": 0.0, "unserved_wh": 0.0, "complete": 0})
            stop = min(end, changes[0])
            if stop - t > 1e-9:
                middle = (t + stop) / 2
                net = solar_power_w(middle, cfg) - load_power_w(middle, cfg)
                hours = (stop - t) / 3600
                after, battery, unserved, unused = _flow(energy_wh, net, stop - t, cfg)
                if first and n % sample_every == 0:
                    record(t, battery, unserved)
                first = False
                row = table[-1]
                row["minimum_soc"] = min(row["minimum_soc"], energy_wh / cfg.battery_capacity_wh,
                                         after / cfg.battery_capacity_wh)
                energy_wh = after
                charge_wh += max(0.0, -battery) * hours
                discharge_wh += max(0.0, battery) * hours
                unserved_wh += unserved * hours
                unused_wh += unused * hours
                row["unserved_wh"] += unserved * hours
                row["end_soc"] = energy_wh / cfg.battery_capacity_wh
                if unserved > 1e-9 and first_unserved_h is None:
                    first_unserved_h = t / 3600
                min_soc = min(min_soc, row["end_soc"])
                max_soc = max(max_soc, row["end_soc"])
                t = stop
            if changes[0] <= stop + 1e-9:
                changes.pop(0)
                if not changes:
                    table[-1]["complete"] = 1
    t = total_steps * cfg.dt_s
    _, battery, unserved, _ = _flow(energy_wh, solar_power_w(t, cfg) - load_power_w(t, cfg), cfg.dt_s, cfg)
    record(t, battery, unserved)
    if orbits is not None:
        orbits.extend(table)
    break_even = break_even_array_m2(cfg)
    summary = {
        "orbit_period_min": period / 60,
        "beta_angle_deg": cfg.beta_angle_deg,
        "final_beta_angle_deg": cfg.beta_at(t),
        "eclipse_duration_min": cfg.eclipse_duration_s / 60,
        "sunlit_duration_min": cfg.sunlit_duration_s / 60,
        "eclipse_fraction": cfg.eclipse_duration_s / period,
        "first_orbit_margin_wh": orbit_margin_wh(cfg),
        "break_even_array_m2": math.nan if break_even is None else break_even,
        "minimum_soc": min_soc,
        "maximum_soc": max_soc,
        "final_soc": energy_wh / cfg.battery_capacity_wh,
        "charge_energy_wh": charge_wh,
        "discharge_energy_wh": discharge_wh,
        "unserved_load_energy_wh": unserved_wh,
        "first_unserved_load_h": math.nan if first_unserved_h is None else first_unserved_h,
        "unused_solar_energy_wh": unused_wh,
        "battery_energy_balance_residual_wh": (cfg.initial_soc * cfg.battery_capacity_wh + charge_wh * cfg.charge_efficiency
                                                  - discharge_wh / cfg.discharge_efficiency - energy_wh),
        "sample_count": len(samples),
    }
    return samples, summary
