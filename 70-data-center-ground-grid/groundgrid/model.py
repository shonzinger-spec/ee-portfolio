from __future__ import annotations

from dataclasses import dataclass, field
import math


@dataclass(frozen=True)
class Config:
    soil_layer_resistivity_ohm_m: tuple[float, ...] = (100.0, 250.0, 60.0)
    soil_layer_thickness_m: tuple[float, ...] = (1.0, 3.0, 20.0)
    grid_width_m: float = 40.0
    grid_length_m: float = 30.0
    grid_spacing_m: float = 5.0
    grid_depth_m: float = 0.6
    rod_count: int = 12
    rod_length_m: float = 3.0
    rod_diameter_m: float = 0.016
    conductor_diameter_m: float = 0.012
    fault_current_a: float = 25_000.0
    grid_current_split_factor: float = 0.60
    decrement_factor: float = 1.0
    fault_duration_s: float = 0.5
    surface_resistivity_ohm_m: float = 3000.0
    surface_layer_thickness_m: float = 0.076
    body_weight_kg: int = 50
    profile_step_m: float = 1.0

    def validate(self) -> None:
        if not self.soil_layer_resistivity_ohm_m or len(self.soil_layer_resistivity_ohm_m) != len(self.soil_layer_thickness_m):
            raise ValueError("soil resistivity and layer thickness vectors must have equal nonzero lengths")
        if any(r <= 0 for r in self.soil_layer_resistivity_ohm_m) or any(h <= 0 for h in self.soil_layer_thickness_m):
            raise ValueError("soil layer resistivities and thicknesses must be positive")
        for name in ("grid_width_m", "grid_length_m", "grid_spacing_m", "grid_depth_m", "rod_length_m",
                     "rod_diameter_m", "conductor_diameter_m", "fault_current_a", "fault_duration_s",
                     "surface_resistivity_ohm_m", "profile_step_m"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.rod_count < 0 or not 0 < self.grid_current_split_factor <= 1 or self.decrement_factor < 1:
            raise ValueError("invalid rods, current split, or decrement factor")
        if self.body_weight_kg not in (50, 70):
            raise ValueError("body_weight_kg must be 50 or 70")
        if not math.isclose(self.grid_width_m / self.grid_spacing_m,
                            round(self.grid_width_m / self.grid_spacing_m), abs_tol=1e-9):
            raise ValueError("grid width must be divisible by grid spacing")
        if not math.isclose(self.grid_length_m / self.grid_spacing_m,
                            round(self.grid_length_m / self.grid_spacing_m), abs_tol=1e-9):
            raise ValueError("grid length must be divisible by grid spacing")

    @property
    def nx(self) -> int:
        return round(self.grid_width_m / self.grid_spacing_m) + 1

    @property
    def ny(self) -> int:
        return round(self.grid_length_m / self.grid_spacing_m) + 1

    @property
    def grid_area_m2(self) -> float:
        return self.grid_width_m * self.grid_length_m

    @property
    def horizontal_conductor_length_m(self) -> float:
        return self.nx * self.grid_length_m + self.ny * self.grid_width_m

    @property
    def total_buried_length_m(self) -> float:
        return self.horizontal_conductor_length_m + self.rod_count * self.rod_length_m

    @property
    def effective_soil_resistivity_ohm_m(self) -> float:
        # Thickness-weighted apparent-resistivity reduction for screening only.
        target_depth = self.grid_depth_m + (self.rod_length_m if self.rod_count else 0.0)
        remaining = target_depth
        weighted = total = 0.0
        for rho, thickness in zip(self.soil_layer_resistivity_ohm_m, self.soil_layer_thickness_m):
            weight = min(remaining, thickness)
            if weight <= 0:
                break
            weighted += rho * weight
            total += weight
            remaining -= weight
        if remaining > 0:
            weighted += self.soil_layer_resistivity_ohm_m[-1] * remaining
            total += remaining
        return weighted / total


@dataclass(frozen=True)
class ProfilePoint:
    x_m: float
    y_m: float
    surface_potential_v: float
    touch_v: float
    step_v: float


def surface_factor_cs(soil_rho: float, surface_rho: float, surface_thickness_m: float) -> float:
    if soil_rho <= 0 or surface_rho <= 0 or surface_thickness_m < 0:
        raise ValueError("resistivities must be positive and surface thickness nonnegative")
    if surface_thickness_m == 0:
        return 1.0
    return 1 - (0.09 * (1 - soil_rho / surface_rho)) / (2 * surface_thickness_m + 0.09)


def tolerable_touch_step_v(cfg: Config, soil_rho: float | None = None) -> tuple[float, float, float]:
    cfg.validate()
    rho = soil_rho if soil_rho is not None else cfg.effective_soil_resistivity_ohm_m
    cs = surface_factor_cs(rho, cfg.surface_resistivity_ohm_m, cfg.surface_layer_thickness_m)
    body_factor = 0.116 if cfg.body_weight_kg == 50 else 0.157
    root_t = math.sqrt(cfg.fault_duration_s)
    touch = (1000 + 1.5 * cs * cfg.surface_resistivity_ohm_m) * body_factor / root_t
    step = (1000 + 6.0 * cs * cfg.surface_resistivity_ohm_m) * body_factor / root_t
    return touch, step, cs


def sverak_grid_resistance_ohm(cfg: Config, soil_rho: float | None = None) -> float:
    """Uniform-soil Sverak estimate; effective layered resistivity is approximate."""
    cfg.validate()
    rho = soil_rho if soil_rho is not None else cfg.effective_soil_resistivity_ohm_m
    a, lt, h = cfg.grid_area_m2, cfg.total_buried_length_m, cfg.grid_depth_m
    return rho * (1 / lt + 1 / math.sqrt(20 * a) * (1 + 1 / (1 + h * math.sqrt(20 / a))))


def grid_current_a(cfg: Config) -> float:
    return cfg.fault_current_a * cfg.grid_current_split_factor * cfg.decrement_factor


def conductor_points(cfg: Config, segment_m: float = 1.0) -> list[tuple[float, float, float]]:
    """Return segment midpoints and lengths for each horizontal grid wire."""
    points: list[tuple[float, float, float]] = []
    count_x = round(cfg.grid_width_m / cfg.grid_spacing_m) + 1
    count_y = round(cfg.grid_length_m / cfg.grid_spacing_m) + 1
    for ix in range(count_x):
        x = ix * cfg.grid_spacing_m
        n = math.ceil(cfg.grid_length_m / segment_m)
        dl = cfg.grid_length_m / n
        points.extend((x, (j + 0.5) * dl, dl) for j in range(n))
    for iy in range(count_y):
        y = iy * cfg.grid_spacing_m
        n = math.ceil(cfg.grid_width_m / segment_m)
        dl = cfg.grid_width_m / n
        points.extend(((j + 0.5) * dl, y, dl) for j in range(n))
    # Rods are grouped as vertical electrodes; their full injection is folded
    # into nearby grid nodes in this reduced-order surface-potential model.
    if cfg.rod_count:
        for j in range(cfg.rod_count):
            points.append(((j % count_x) * cfg.grid_spacing_m,
                           (j // count_x) * cfg.grid_spacing_m, cfg.rod_length_m))
    return points


def surface_potential_v(x: float, y: float, cfg: Config, sources: list[tuple[float, float, float]] | None = None) -> float:
    rho = cfg.effective_soil_resistivity_ohm_m
    current = grid_current_a(cfg)
    sources = sources if sources is not None else conductor_points(cfg)
    total_length = sum(source[2] for source in sources)
    # Point-source Green function in homogeneous half-space; equal current per
    # conductor length is a deliberately simplified distribution assumption.
    potential = 0.0
    for sx, sy, dl in sources:
        r = math.sqrt((x - sx) ** 2 + (y - sy) ** 2 + cfg.grid_depth_m**2)
        segment_current = current * dl / total_length
        potential += rho * segment_current / (2 * math.pi * r)
    return potential


def voltage_profile(cfg: Config) -> tuple[list[ProfilePoint], dict[str, float]]:
    cfg.validate()
    rg = sverak_grid_resistance_ohm(cfg)
    ig = grid_current_a(cfg)
    gpr = rg * ig
    touch_limit, step_limit, cs = tolerable_touch_step_v(cfg)
    sources = conductor_points(cfg)
    xs = [i * cfg.profile_step_m for i in range(round(cfg.grid_width_m / cfg.profile_step_m) + 1)]
    ys = [j * cfg.profile_step_m for j in range(round(cfg.grid_length_m / cfg.profile_step_m) + 1)]
    surface = {(x, y): min(gpr, surface_potential_v(x, y, cfg, sources)) for x in xs for y in ys}
    points = []
    max_touch = max_step = 0.0
    worst_touch = (0.0, 0.0)
    worst_step = (0.0, 0.0)
    for x in xs:
        for y in ys:
            local = surface[(x, y)]
            touch = abs(gpr - local)
            candidates = []
            if x + 1.0 in xs:
                candidates.append(abs(surface[(x + 1.0, y)] - local))
            if y + 1.0 in ys:
                candidates.append(abs(surface[(x, y + 1.0)] - local))
            step = max(candidates, default=0.0)
            points.append(ProfilePoint(x, y, local, touch, step))
            if touch > max_touch:
                max_touch, worst_touch = touch, (x, y)
            if step > max_step:
                max_step, worst_step = step, (x, y)
    summary = {
        "effective_soil_resistivity_ohm_m": cfg.effective_soil_resistivity_ohm_m,
        "grid_resistance_estimate_ohm": rg,
        "grid_current_a": ig,
        "ground_potential_rise_v": gpr,
        "surface_layer_factor_cs": cs,
        "tolerable_touch_50_or_70kg_v": touch_limit,
        "tolerable_step_50_or_70kg_v": step_limit,
        "estimated_max_touch_v": max_touch,
        "estimated_max_step_v": max_step,
        "touch_limit_ratio": max_touch / touch_limit,
        "step_limit_ratio": max_step / step_limit,
        "touch_worst_x_m": worst_touch[0],
        "touch_worst_y_m": worst_touch[1],
        "step_worst_x_m": worst_step[0],
        "step_worst_y_m": worst_step[1],
    }
    return points, summary
