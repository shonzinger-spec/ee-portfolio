from __future__ import annotations

from dataclasses import dataclass, fields, replace
import math

COPPER_RHO_20_OHM_M = 1.724e-8
COPPER_ALPHA_PER_C = 0.00393
COPPER_DENSITY_KG_M3 = 8960.0
COPPER_CP_J_KG_K = 385.0
COPPER_K_W_M_K = 400.0
STEFAN_BOLTZMANN = 5.670374e-8
HOTTEST_C = 250.0  # the run stops above this


@dataclass(frozen=True)
class Config:
    length_m: float = 60.0
    dx_m: float = 0.5
    duration_s: float = 24 * 3600.0
    dt_s: float = 5.0
    voltage_ll_v: float = 415.0
    power_factor: float = 0.98
    conductor_area_per_phase_m2: float = 0.002
    phase_conductors: int = 3
    exposed_perimeter_m_per_m: float = 0.6
    ambient_base_c: float = 26.0
    ambient_swing_c: float = 3.0
    airflow_min_m_s: float = 0.15
    airflow_max_m_s: float = 1.8
    seed_load_kw: float = 220.0
    rack_spacing_m: float = 5.0
    # Extra resistance from uneven AC current in thick bars; 1.0 leaves it out.
    ac_resistance_ratio: float = 1.0
    # Radiation from the surface; 0 leaves it out.
    emissivity: float = 0.0
    # Days run before the recorded one, so that it starts warm.
    warm_up_days: int = 1

    def validate(self) -> None:
        for field in fields(self):
            if not math.isfinite(getattr(self, field.name)):
                raise ValueError(f"{field.name} must be finite")
        for name in ("seed_load_kw", "airflow_min_m_s", "length_m", "dx_m", "duration_s", "dt_s", "voltage_ll_v", "power_factor",
                     "conductor_area_per_phase_m2", "phase_conductors", "exposed_perimeter_m_per_m",
                     "rack_spacing_m"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.airflow_max_m_s < self.airflow_min_m_s:
            raise ValueError("airflow limits are reversed")
        if self.ac_resistance_ratio < 1:
            raise ValueError("ac_resistance_ratio must be at least 1")
        if not 0 <= self.emissivity <= 1:
            raise ValueError("emissivity must be in [0, 1]")
        if self.warm_up_days < 0 or self.warm_up_days != int(self.warm_up_days):
            raise ValueError("warm_up_days must be a whole number of days")
        nodes = round(self.length_m / self.dx_m) + 1
        alpha = self.axial_conductance_w_m_k / self.thermal_capacity_j_m_k
        diffusion_number = alpha * self.dt_s / self.dx_m**2
        convection_number = self.max_ua_w_m_k * self.dt_s / self.thermal_capacity_j_m_k
        if nodes < 3 or not math.isclose((nodes - 1) * self.dx_m, self.length_m, abs_tol=1e-9):
            raise ValueError("length_m must be an integer multiple of dx_m and yield at least 3 nodes")
        if diffusion_number + convection_number > 0.5:
            raise ValueError("explicit finite-difference time step is unstable; reduce dt_s or increase dx_m")
        if not 0 < self.power_factor <= 1:
            raise ValueError("power_factor must be in (0, 1]")

    @property
    def nodes(self) -> int:
        return round(self.length_m / self.dx_m) + 1

    @property
    def thermal_capacity_j_m_k(self) -> float:
        copper_volume_per_m = self.phase_conductors * self.conductor_area_per_phase_m2
        return copper_volume_per_m * COPPER_DENSITY_KG_M3 * COPPER_CP_J_KG_K

    @property
    def axial_conductance_w_m_k(self) -> float:
        return self.phase_conductors * self.conductor_area_per_phase_m2 * COPPER_K_W_M_K

    @property
    def max_ua_w_m_k(self) -> float:
        hot, cool = HOTTEST_C + 273.15, self.ambient_base_c + self.ambient_swing_c + 273.15
        radiation = self.emissivity * STEFAN_BOLTZMANN * (hot + cool) * (hot**2 + cool**2)
        return (5.0 + 8.0 * math.sqrt(self.airflow_max_m_s) + radiation) * self.exposed_perimeter_m_per_m


@dataclass(frozen=True)
class Rack:
    position_m: float
    nominal_kw: float
    phase: float


def default_racks(cfg: Config) -> list[Rack]:
    count = int(cfg.length_m // cfg.rack_spacing_m)
    return [Rack((i + 0.5) * cfg.rack_spacing_m, cfg.seed_load_kw * (0.72 + 0.56 * ((i * 7) % 11) / 10.0), i * 0.71)
            for i in range(count)]


def ambient_c(time_s: float, cfg: Config) -> float:
    return cfg.ambient_base_c + cfg.ambient_swing_c * math.sin(2 * math.pi * (time_s / 86400.0 - 0.25))


def airflow_profile_m_s(position_m: float, time_s: float, cfg: Config) -> float:
    spatial = 0.5 + 0.5 * math.sin(2 * math.pi * position_m / max(cfg.length_m, 1.0) + 0.4)
    daily = 0.5 + 0.5 * math.cos(2 * math.pi * time_s / 86400.0)
    return cfg.airflow_min_m_s + (cfg.airflow_max_m_s - cfg.airflow_min_m_s) * (0.15 + 0.55 * spatial + 0.30 * daily)


def rack_power_kw(rack: Rack, time_s: float) -> float:
    hour = (time_s / 3600.0) % 24.0  # the same profile every day
    daytime = 0.5 + 0.5 * math.sin(2 * math.pi * (hour - 8.0) / 24.0)
    batch_peak = math.exp(-0.5 * ((hour - (13.0 + rack.phase % 3.0)) / 1.4) ** 2)
    modulation = 0.76 + 0.18 * daytime + 0.20 * batch_peak * (0.75 + 0.25 * math.sin(rack.phase))
    return rack.nominal_kw * modulation


def powers_by_node(racks: list[Rack], time_s: float, cfg: Config) -> list[float]:
    powers = [0.0] * cfg.nodes
    for rack in racks:
        i = min(cfg.nodes - 1, max(0, round(rack.position_m / cfg.dx_m)))
        powers[i] += rack_power_kw(rack, time_s) * 1000.0
    return powers


def downstream_current_a(node_loads_w: list[float], cfg: Config) -> list[float]:
    running = 0.0
    current = [0.0] * len(node_loads_w)
    for i in range(len(node_loads_w) - 1, -1, -1):
        running += node_loads_w[i]
        current[i] = running / (math.sqrt(3) * cfg.voltage_ll_v * cfg.power_factor)
    return current


def copper_resistance_ohm_m(temperature_c: float, cfg: Config) -> float:
    return cfg.ac_resistance_ratio * (COPPER_RHO_20_OHM_M / cfg.conductor_area_per_phase_m2) * (1 + COPPER_ALPHA_PER_C * (temperature_c - 20.0))


def step_temperature_c(temperature_c: list[float], current_a: list[float], time_s: float, cfg: Config) -> list[float]:
    """Forward Euler: conduction along the bars, loss to the air, and I²R that grows with temperature.

    Three phase conductors share the enclosure perimeter. Ends use zero axial
    heat flux (insulated Neumann boundary).
    """
    n = len(temperature_c)
    axial = cfg.axial_conductance_w_m_k / cfg.dx_m**2
    capacity = cfg.thermal_capacity_j_m_k
    ta = ambient_c(time_s, cfg)
    result = [0.0] * n
    for i in range(n):
        t = temperature_c[i]
        left = temperature_c[i - 1] if i > 0 else temperature_c[1]
        right = temperature_c[i + 1] if i + 1 < n else temperature_c[n - 2]
        airflow = airflow_profile_m_s(i * cfg.dx_m, time_s, cfg)
        h = 5.0 + 8.0 * math.sqrt(airflow)
        if cfg.emissivity:
            hot, cool = t + 273.15, ta + 273.15
            h += cfg.emissivity * STEFAN_BOLTZMANN * (hot + cool) * (hot**2 + cool**2)
        ua = h * cfg.exposed_perimeter_m_per_m
        resistance = copper_resistance_ohm_m(t, cfg)
        heat_w_m = cfg.phase_conductors * current_a[i] ** 2 * resistance
        conduction = axial * (left - 2 * t + right)
        convection = ua * (ta - t)
        result[i] = t + cfg.dt_s * (conduction + convection + heat_w_m) / capacity
    return result


def simulate(cfg: Config = Config(), sample_interval_s: float = 60.0) -> tuple[list[float], list[list[float]], list[list[float]]]:
    cfg.validate()
    if not sample_interval_s > 0:
        raise ValueError("sample_interval_s must be positive")
    racks = default_racks(cfg)
    temp = [ambient_c(0, cfg)] * cfg.nodes
    times: list[float] = []
    temperatures: list[list[float]] = []
    currents: list[list[float]] = []
    sample_every = max(1, round(sample_interval_s / cfg.dt_s))
    steps = round(cfg.duration_s / cfg.dt_s)
    if not math.isclose(steps * cfg.dt_s, cfg.duration_s, abs_tol=1e-9):
        raise ValueError("duration_s must be an integer multiple of dt_s")
    warm_up = round(int(cfg.warm_up_days) * 86400 / cfg.dt_s)
    for n in range(-warm_up, steps + 1):
        t = n * cfg.dt_s
        loads = powers_by_node(racks, t, cfg)
        current = downstream_current_a(loads, cfg)
        if n >= 0 and (n % sample_every == 0 or n == steps):
            times.append(t)
            temperatures.append(temp.copy())
            currents.append(current)
        if n < steps:
            temp = step_temperature_c(temp, current, t, cfg)
            if any(not math.isfinite(x) or x < -50 or x > HOTTEST_C for x in temp):
                raise RuntimeError(f"temperature state diverged or left physical guardrail at t={t:g}s")
    return times, temperatures, currents


def summarize(times: list[float], temperatures: list[list[float]], currents: list[list[float]], cfg: Config) -> dict[str, float]:
    flat = [v for row in temperatures for v in row]
    peak_index = max(range(len(flat)), key=flat.__getitem__)
    time_index, node_index = divmod(peak_index, cfg.nodes)
    return {
        "peak_temperature_c": flat[peak_index],
        "peak_temperature_position_m": node_index * cfg.dx_m,
        "peak_temperature_time_h": times[time_index] / 3600.0,
        "peak_inlet_current_a": max(max(row) for row in currents),
        "final_inlet_current_a": max(currents[-1]),
        "rise_over_hottest_ambient_c": flat[peak_index] - cfg.ambient_base_c - cfg.ambient_swing_c,
    }


SENSITIVITY_CASES = (
    ("as modeled", {}),
    ("AC resistance 10% higher", {"ac_resistance_ratio": 1.1}),
    ("AC resistance 30% higher", {"ac_resistance_ratio": 1.3}),
    ("radiation from bare copper, emissivity 0.1", {"emissivity": 0.1}),
    ("radiation from painted surfaces, emissivity 0.9", {"emissivity": 0.9}),
    ("half the airflow", {"airflow_min_m_s": 0.075, "airflow_max_m_s": 0.9}),
)


def sensitivity(cfg: Config) -> list[tuple[str, float]]:
    """Peak temperature when the main left-out or assumed effects change."""
    return [(name, summarize(*simulate(changed), changed)["peak_temperature_c"])
            for name, changes in SENSITIVITY_CASES for changed in [replace(cfg, **changes)]]
