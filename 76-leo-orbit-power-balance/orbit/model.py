from __future__ import annotations

from dataclasses import dataclass
import math

EARTH_MU_M3_S2 = 3.986004418e14
EARTH_RADIUS_M = 6_378_136.6
SOLAR_CONSTANT_W_M2 = 1361.0
AU_M = 149_597_870_700.0


@dataclass(frozen=True)
class Config:
    altitude_km: float = 550.0
    inclination_deg: float = 51.6
    raan_deg: float = 0.0
    sun_declination_deg: float = 0.0
    sun_right_ascension_deg: float = 0.0
    duration_days: float = 3.0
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
    charge_efficiency: float = 0.94
    discharge_efficiency: float = 0.92

    def validate(self) -> None:
        for name in ("altitude_km", "duration_days", "dt_s", "solar_array_area_m2", "solar_distance_au",
                     "battery_capacity_wh", "communications_duration_s"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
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
    def beta_angle_deg(self) -> float:
        i = math.radians(self.inclination_deg)
        dec = math.radians(self.sun_declination_deg)
        delta_ra = math.radians(self.raan_deg - self.sun_right_ascension_deg)
        sin_beta = math.sin(i) * math.cos(dec) * math.sin(delta_ra) + math.cos(i) * math.sin(dec)
        return math.degrees(math.asin(max(-1.0, min(1.0, sin_beta))))

    @property
    def eclipse_half_angle_rad(self) -> float:
        ratio = EARTH_RADIUS_M / self.orbit_radius_m
        beta = math.radians(self.beta_angle_deg)
        denom = math.cos(beta)
        threshold = math.sqrt(max(0.0, 1 - ratio**2))
        if denom <= threshold:
            return 0.0
        return math.acos(max(-1.0, min(1.0, threshold / denom)))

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


def is_eclipse(time_s: float, cfg: Config) -> bool:
    half = cfg.eclipse_half_angle_rad
    if half <= 0:
        return False
    phase = (2 * math.pi * (time_s % cfg.orbit_period_s) / cfg.orbit_period_s)
    relative = (phase - math.pi + math.pi) % (2 * math.pi) - math.pi
    return abs(relative) <= half


def solar_power_w(time_s: float, cfg: Config) -> float:
    if is_eclipse(time_s, cfg):
        return 0.0
    return (SOLAR_CONSTANT_W_M2 / cfg.solar_distance_au**2 * cfg.solar_array_area_m2 *
            cfg.array_efficiency * (1 - cfg.array_degradation) * cfg.panel_incidence_cosine)


def load_power_w(time_s: float, cfg: Config) -> float:
    phase = time_s % cfg.orbit_period_s
    return cfg.payload_base_w + (cfg.communications_extra_w if phase < cfg.communications_duration_s else 0.0)


def simulate(cfg: Config = Config(), sample_interval_s: float = 60.0) -> tuple[list[Sample], dict[str, float]]:
    cfg.validate()
    if sample_interval_s <= 0:
        raise ValueError("sample interval must be positive")
    total_steps = round(cfg.duration_days * 86400 / cfg.dt_s)
    sample_every = max(1, round(sample_interval_s / cfg.dt_s))
    energy_wh = cfg.battery_capacity_wh * cfg.initial_soc
    min_energy_wh = cfg.battery_capacity_wh * cfg.minimum_soc
    max_energy_wh = cfg.battery_capacity_wh * cfg.maximum_soc
    charge_wh = discharge_wh = unserved_wh = 0.0
    samples: list[Sample] = []
    min_soc = cfg.initial_soc
    max_soc = cfg.initial_soc
    for n in range(total_steps + 1):
        t = n * cfg.dt_s
        solar = solar_power_w(t, cfg)
        load = load_power_w(t, cfg)
        net_w = solar - load
        battery_power = 0.0
        unserved = 0.0
        if net_w >= 0:
            accepted = min(net_w, max(0.0, (max_energy_wh - energy_wh) * 3600 / (cfg.charge_efficiency * cfg.dt_s)))
            energy_wh = min(max_energy_wh, energy_wh + accepted * cfg.charge_efficiency * cfg.dt_s / 3600)
            battery_power = -accepted
            charge_wh += accepted * cfg.dt_s / 3600
        else:
            requested = -net_w
            deliverable = max(0.0, (energy_wh - min_energy_wh) * 3600 * cfg.discharge_efficiency / cfg.dt_s)
            delivered = min(requested, deliverable)
            energy_wh = max(min_energy_wh, energy_wh - delivered * cfg.dt_s / (3600 * cfg.discharge_efficiency))
            battery_power = delivered
            unserved = requested - delivered
            discharge_wh += delivered * cfg.dt_s / 3600
            unserved_wh += unserved * cfg.dt_s / 3600
        soc = energy_wh / cfg.battery_capacity_wh
        min_soc = min(min_soc, soc); max_soc = max(max_soc, soc)
        if n % sample_every == 0 or n == total_steps:
            phase = 2 * math.pi * (t % cfg.orbit_period_s) / cfg.orbit_period_s
            samples.append(Sample(t / 3600, int(t // cfg.orbit_period_s), math.degrees(phase),
                                  is_eclipse(t, cfg), solar, load, battery_power, soc, unserved,
                                  charge_wh, discharge_wh))
    summary = {
        "orbit_period_min": cfg.orbit_period_s / 60,
        "beta_angle_deg": cfg.beta_angle_deg,
        "eclipse_duration_min": cfg.eclipse_duration_s / 60,
        "sunlit_duration_min": cfg.sunlit_duration_s / 60,
        "eclipse_fraction": cfg.eclipse_duration_s / cfg.orbit_period_s,
        "minimum_soc": min_soc,
        "maximum_soc": max_soc,
        "final_soc": energy_wh / cfg.battery_capacity_wh,
        "charge_energy_wh": charge_wh,
        "discharge_energy_wh": discharge_wh,
        "unserved_load_energy_wh": unserved_wh,
        "battery_energy_balance_residual_wh": (cfg.initial_soc * cfg.battery_capacity_wh + charge_wh * cfg.charge_efficiency
                                                  - discharge_wh / cfg.discharge_efficiency - energy_wh),
        "sample_count": len(samples),
    }
    return samples, summary
