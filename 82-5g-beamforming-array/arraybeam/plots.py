from __future__ import annotations

import math
from pathlib import Path

from .model import Config, array_factor_power, element_phases, sample_principal_plane


def write_2d(path: Path, cfg: Config) -> None:
    data = sample_principal_plane(cfg)
    width, height = 1100, 620
    left, right, top, bottom = 82, 1050, 68, 530
    floor_db = -50.0
    x = lambda a: left + (a + 90.0) / 180.0 * (right - left)
    y = lambda db: bottom - (max(floor_db, db) - floor_db) / (0.0 - floor_db) * (bottom - top)
    points = []
    for angle, power in data:
        db = 10.0 * math.log10(max(power, 1e-12))
        points.append(f"{x(angle):.2f},{y(db):.2f}")
    grid = []
    for db in (0, -10, -20, -30, -40, -50):
        yy = y(db)
        grid.append(f'<line x1="{left}" y1="{yy:.2f}" x2="{right}" y2="{yy:.2f}" stroke="#34424b"/><text x="{left-12}" y="{yy+4:.2f}" text-anchor="end">{db}</text>')
    for angle in (-90, -60, -30, 0, 30, 45, 60, 90):
        xx = x(angle)
        grid.append(f'<line x1="{xx:.2f}" y1="{top}" x2="{xx:.2f}" y2="{bottom}" stroke="#26343d"/><text x="{xx:.2f}" y="{bottom+24}" text-anchor="middle">{angle}°</text>')
    marker = x(cfg.steering_angle_deg)
    path.write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<rect width="100%" height="100%" fill="#101820"/><g fill="#e8eef2" font-family="sans-serif" font-size="13">{''.join(grid)}</g>
<line x1="{marker:.2f}" y1="{top}" x2="{marker:.2f}" y2="{bottom}" stroke="#ffc857" stroke-dasharray="7 6"/>
<polyline points="{' '.join(points)}" fill="none" stroke="#55d6be" stroke-width="2.2"/>
<text x="{left}" y="32" fill="#f2f5f7" font-family="sans-serif" font-size="20">{cfg.elements}-element array — normalized principal-plane array factor</text>
<text x="{(left+right)/2}" y="{height-28}" text-anchor="middle" fill="#d9e2e8" font-family="sans-serif" font-size="15">Angle from broadside (degrees); azimuth = 0°</text>
<text x="20" y="{(top+bottom)/2}" transform="rotate(-90 20 {(top+bottom)/2})" text-anchor="middle" fill="#d9e2e8" font-family="sans-serif" font-size="15">Normalized array-factor power (dB)</text>
<text x="{right}" y="54" text-anchor="end" fill="#ffc857" font-family="sans-serif" font-size="13">steer {cfg.steering_angle_deg:g}°</text></svg>''')


def surface_profile(cfg: Config) -> list[tuple[float, float]]:
    """Field strength against the angle from the array axis, with extra points where it is strong.

    A line of identical elements radiates the same in every direction around
    its axis, so this one curve, turned about the axis, is the whole 3D pattern.
    """
    phases = element_phases(cfg)
    field = lambda angle: math.sqrt(array_factor_power(90.0 - angle, cfg=cfg, phases=phases))
    beam_deg = math.degrees(1.0 / (cfg.elements * cfg.spacing_wavelengths))
    fine = min(1.0, max(0.02, beam_deg / 12.0))
    points = []
    steps = math.ceil(180.0 / fine)
    for i in range(steps + 1):
        angle = 180.0 * i / steps
        value = field(angle)
        if value >= 0.15 or i % max(1, round(1.0 / fine)) == 0 or i == steps:
            points.append((angle, value))
    return points


def write_3d(path: Path, cfg: Config) -> None:
    width, height = 820, 760
    center_x, center_y, scale = 410.0, 380.0, 285.0
    profile = surface_profile(cfg)

    def project(angle: float, radius: float, turn: float) -> str:
        along = radius * math.cos(math.radians(angle))
        away = radius * math.sin(math.radians(angle))
        yy, zz = away * math.cos(turn), away * math.sin(turn)
        # Orthographic view using a compact isometric basis; the array axis is x.
        sx = (along - zz) * 0.70710678
        sy = (along + zz) * 0.40824829 - yy * 0.81649658
        return f"{center_x + scale * sx:.1f},{center_y + scale * sy:.1f}"

    def color(radius: float) -> str:
        db = 20 * math.log10(max(radius, 1e-5))
        return "#ffc857" if db > -3 else "#55d6be" if db > -12 else "#4386aa" if db > -30 else "#34424b"

    lines = []
    for k in range(36):
        turn = 2 * math.pi * k / 36
        run = [profile[0]]
        for point in profile[1:]:
            run.append(point)
            if color(point[1]) != color(run[0][1]) or point is profile[-1]:
                lines.append((max(r for _, r in run), run[0][1], [project(a, r, turn) for a, r in run]))
                run = [point]
    peaks = [profile[i] for i in range(1, len(profile) - 1)
             if profile[i][1] >= 0.3 and profile[i - 1][1] < profile[i][1] >= profile[i + 1][1]]
    for angle, radius in peaks:
        lines.append((radius, radius, [project(angle, radius, 2 * math.pi * k / 72) for k in range(73)]))
    lines.sort(key=lambda item: item[0])
    joined = " ".join
    drawn = "".join(f'<polyline points="{joined(points)}" fill="none" stroke="{color(radius)}" stroke-width="1.1"/>'
                    for _, radius, points in lines)
    path.write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<rect width="100%" height="100%" fill="#101820"/><text x="36" y="38" fill="#f2f5f7" font-family="sans-serif" font-size="20">Idealized 3D pattern of {cfg.elements} elements, steered to {cfg.steering_angle_deg:g}°</text>
<text x="36" y="62" fill="#d9e2e8" font-family="sans-serif" font-size="13">Distance from the center is field strength. A line of equal elements makes a cone, not a pencil beam.</text>
<g>{drawn}</g><text x="36" y="730" fill="#d9e2e8" font-family="sans-serif" font-size="12">Gold: within 3 dB of the peak · teal: within 12 dB · blue and gray: weaker</text></svg>''')
