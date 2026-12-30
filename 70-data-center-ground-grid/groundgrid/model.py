from __future__ import annotations

from dataclasses import dataclass, field
import math


REACH_M = 1.0  # arm reach for touch voltage and stride for step voltage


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
    fault_current_a: float = 25_000.0
    grid_current_split_factor: float = 0.60
    decrement_factor: float = 1.0
    fault_duration_s: float = 0.5
    surface_resistivity_ohm_m: float = 3000.0
    surface_layer_thickness_m: float = 0.076
    body_weight_kg: int = 50
    profile_step_m: float = 1.0
    map_margin_m: float = 2.0

    def validate(self) -> None:
        numbers = (*self.soil_layer_resistivity_ohm_m, *self.soil_layer_thickness_m,
                   *(v for v in vars(self).values() if not isinstance(v, tuple)))
        if not all(math.isfinite(v) for v in numbers):
            raise ValueError("every setting must be a finite number")
        if not self.soil_layer_resistivity_ohm_m or len(self.soil_layer_resistivity_ohm_m) != len(self.soil_layer_thickness_m):
            raise ValueError("soil resistivity and layer thickness vectors must have equal nonzero lengths")
        if any(r <= 0 for r in self.soil_layer_resistivity_ohm_m) or any(h <= 0 for h in self.soil_layer_thickness_m):
            raise ValueError("soil layer resistivities and thicknesses must be positive")
        for name in ("grid_width_m", "grid_length_m", "grid_spacing_m", "grid_depth_m", "rod_length_m",
                     "fault_current_a", "surface_resistivity_ohm_m", "profile_step_m"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.surface_layer_thickness_m < 0 or self.map_margin_m < REACH_M:
            raise ValueError("surface thickness must be nonnegative and the map must extend at least 1 m past the grid")
        if not 0.03 <= self.fault_duration_s <= 3.0:
            raise ValueError("fault_duration_s must be 0.03 to 3 s, the range of the body-current equation")
        if self.rod_count != int(self.rod_count) or self.rod_count < 0 or not 0 < self.grid_current_split_factor <= 1 or self.decrement_factor < 1:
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
    touch_v: float | None  # None where the grid is out of reach
    step_v: float


def surface_factor_cs(soil_rho: float, surface_rho: float, surface_thickness_m: float) -> float:
    if soil_rho <= 0 or surface_rho <= 0 or surface_thickness_m < 0:
        raise ValueError("resistivities must be positive and surface thickness nonnegative")
    if surface_thickness_m == 0:
        return 1.0
    return 1 - (0.09 * (1 - soil_rho / surface_rho)) / (2 * surface_thickness_m + 0.09)


def tolerable_touch_step_v(cfg: Config, soil_rho: float | None = None) -> tuple[float, float, float]:
    cfg.validate()
    # Cs compares the surface layer with the soil directly under it.
    rho = soil_rho if soil_rho is not None else cfg.soil_layer_resistivity_ohm_m[0]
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


def rod_positions(cfg: Config) -> list[tuple[float, float]]:
    """Space the rods evenly around the grid perimeter, starting at a corner."""
    w, l = cfg.grid_width_m, cfg.grid_length_m
    positions = []
    for k in range(int(cfg.rod_count)):
        s = k * 2 * (w + l) / cfg.rod_count
        if s <= w:
            positions.append((s, 0.0))
        elif s <= w + l:
            positions.append((w, s - w))
        elif s <= 2 * w + l:
            positions.append((2 * w + l - s, l))
        else:
            positions.append((0.0, 2 * (w + l) - s))
    return positions


def conductor_points(cfg: Config, segment_m: float = 1.0) -> list[tuple[float, float, float, float]]:
    """Return x, y, depth and length for each conductor and rod segment."""
    points: list[tuple[float, float, float, float]] = []
    h = cfg.grid_depth_m
    n = math.ceil(cfg.grid_length_m / segment_m)
    dl = cfg.grid_length_m / n
    for ix in range(cfg.nx):
        points.extend((ix * cfg.grid_spacing_m, (j + 0.5) * dl, h, dl) for j in range(n))
    n = math.ceil(cfg.grid_width_m / segment_m)
    dl = cfg.grid_width_m / n
    for iy in range(cfg.ny):
        points.extend(((j + 0.5) * dl, iy * cfg.grid_spacing_m, h, dl) for j in range(n))
    n = math.ceil(cfg.rod_length_m / segment_m)
    dl = cfg.rod_length_m / n
    for x, y in rod_positions(cfg):
        points.extend((x, y, h + (j + 0.5) * dl, dl) for j in range(n))
    return points


def surface_potential_v(x: float, y: float, cfg: Config,
                        sources: list[tuple[float, float, float, float]] | None = None) -> float:
    sources = sources if sources is not None else conductor_points(cfg)
    # Point sources in a homogeneous half-space. Equal current per conductor
    # length is a deliberately simplified distribution assumption.
    total = sum(dl / math.sqrt((x - sx) ** 2 + (y - sy) ** 2 + depth ** 2) for sx, sy, depth, dl in sources)
    length = sum(source[3] for source in sources)
    return cfg.effective_soil_resistivity_ohm_m * grid_current_a(cfg) * total / (2 * math.pi * length)


def _axis(size: float, cfg: Config) -> list[float]:
    """Map coordinates no further apart than the requested spacing, always including both grid edges."""
    inside = math.ceil(size / cfg.profile_step_m - 1e-9)
    outside = math.ceil(cfg.map_margin_m / cfg.profile_step_m - 1e-9)
    margin = [cfg.map_margin_m * k / outside for k in range(1, outside + 1)]
    return [-m for m in reversed(margin)] + [size * k / inside for k in range(inside + 1)] + [size + m for m in margin]


def voltage_profile(cfg: Config) -> tuple[list[ProfilePoint], dict[str, float]]:
    cfg.validate()
    rg = sverak_grid_resistance_ohm(cfg)
    ig = grid_current_a(cfg)
    gpr = rg * ig
    touch_limit, step_limit, cs = tolerable_touch_step_v(cfg)
    sources = conductor_points(cfg)
    known: dict[tuple[float, float], float] = {}

    def potential(x: float, y: float) -> float:
        key = (round(x, 9), round(y, 9))
        if key not in known:
            known[key] = surface_potential_v(*key, cfg, sources)
        return known[key]

    strides = [(REACH_M * math.cos(k * math.pi / 4), REACH_M * math.sin(k * math.pi / 4)) for k in range(8)]
    points = []
    limited = 0
    for x in _axis(cfg.grid_width_m, cfg):
        for y in _axis(cfg.grid_length_m, cfg):
            local = potential(x, y)
            # The step is taken 1 m away in eight directions, whatever the map spacing.
            step = max(abs(potential(x + dx, y + dy) - local) for dx, dy in strides)
            gap = math.hypot(max(-x, 0.0, x - cfg.grid_width_m), max(-y, 0.0, y - cfg.grid_length_m))
            limited += local > gpr
            touch = abs(gpr - min(gpr, local)) if gap <= REACH_M + 1e-9 else None
            points.append(ProfilePoint(x, y, min(gpr, local), touch, step))
    # Reach straight off each corner falls between map points, so check it separately.
    d = REACH_M * math.sqrt(0.5)
    corners = [(x, y) for x in (-d, cfg.grid_width_m + d) for y in (-d, cfg.grid_length_m + d)]
    touch_v, touch_x, touch_y = max([(p.touch_v, p.x_m, p.y_m) for p in points if p.touch_v is not None]
                                    + [(gpr - min(gpr, potential(x, y)), x, y) for x, y in corners])
    worst_step = max(points, key=lambda p: p.step_v)
    summary = {
        "effective_soil_resistivity_ohm_m": cfg.effective_soil_resistivity_ohm_m,
        "grid_resistance_estimate_ohm": rg,
        "grid_current_a": ig,
        "ground_potential_rise_v": gpr,
        "surface_layer_factor_cs": cs,
        "tolerable_touch_50_or_70kg_v": touch_limit,
        "tolerable_step_50_or_70kg_v": step_limit,
        "estimated_max_touch_v": touch_v,
        "estimated_max_step_v": worst_step.step_v,
        "touch_limit_ratio": touch_v / touch_limit,
        "step_limit_ratio": worst_step.step_v / step_limit,
        "touch_worst_x_m": touch_x,
        "touch_worst_y_m": touch_y,
        "step_worst_x_m": worst_step.x_m,
        "step_worst_y_m": worst_step.y_m,
        "map_points_limited_to_gpr": limited,
    }
    return points, summary
