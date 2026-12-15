from __future__ import annotations

import math
from pathlib import Path

from .model import Config, element_phases, sample_principal_plane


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
<text x="{left}" y="32" fill="#f2f5f7" font-family="sans-serif" font-size="20">64-element ULA — normalized principal-plane array factor</text>
<text x="{(left+right)/2}" y="{height-28}" text-anchor="middle" fill="#d9e2e8" font-family="sans-serif" font-size="15">Angle from broadside (degrees); azimuth = 0°</text>
<text x="20" y="{(top+bottom)/2}" transform="rotate(-90 20 {(top+bottom)/2})" text-anchor="middle" fill="#d9e2e8" font-family="sans-serif" font-size="15">Normalized array-factor power (dB)</text>
<text x="{right}" y="54" text-anchor="end" fill="#ffc857" font-family="sans-serif" font-size="13">steer {cfg.steering_angle_deg:g}°</text></svg>''')


def write_3d(path: Path, cfg: Config) -> None:
    width, height = 820, 760
    center_x, center_y = 410.0, 380.0
    scale = 285.0
    phases = element_phases(cfg)
    theta_count, phi_count = 36, 72
    vertices: list[list[tuple[float, float, float]]] = []
    powers: list[list[float]] = []
    for ti in range(theta_count + 1):
        theta = math.pi * ti / theta_count
        ring_points = []
        ring_power = []
        for pi in range(phi_count):
            phi = 2.0 * math.pi * pi / phi_count
            dx = math.sin(theta) * math.cos(phi)
            dy = math.cos(theta)
            dz = math.sin(theta) * math.sin(phi)
            # A ULA factor depends only on the direction cosine along its axis.
            # Preserve the exact x-direction cosine for the full-sphere evaluation.
            field = sum(complex(math.cos(2*math.pi*(p.position_m/cfg.wavelength_m)*dx + math.radians(p.quantized_phase_deg)),
                                math.sin(2*math.pi*(p.position_m/cfg.wavelength_m)*dx + math.radians(p.quantized_phase_deg))) for p in phases) / cfg.elements
            power = abs(field) ** 2
            radius = math.sqrt(power)
            ring_points.append((radius * dx, radius * dy, radius * dz))
            ring_power.append(power)
        vertices.append(ring_points)
        powers.append(ring_power)

    def project(v: tuple[float, float, float]) -> tuple[float, float]:
        xx, yy, zz = v
        # Orthographic view from (4, 3, 5) using a compact isometric basis.
        sx = (xx - zz) * 0.70710678
        sy = (xx + zz) * 0.40824829 - yy * 0.81649658
        return center_x + scale * sx, center_y + scale * sy

    def color(power: float) -> str:
        db = 10 * math.log10(max(power, 1e-10))
        if db > -6:
            return "#ffc857"
        if db > -15:
            return "#55d6be"
        if db > -30:
            return "#4386aa"
        return "#34424b"

    polylines = []
    for row in range(0, theta_count + 1, 2):
        pts = [project(v) for v in vertices[row]]
        avg = sum(powers[row]) / len(powers[row])
        polylines.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a,b in pts)}" fill="none" stroke="{color(avg)}" stroke-width="1.2"/>')
    for col in range(0, phi_count, 3):
        pts = [project(vertices[row][col]) for row in range(theta_count + 1)]
        avg = sum(powers[row][col] for row in range(theta_count + 1)) / (theta_count + 1)
        polylines.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a,b in pts)}" fill="none" stroke="{color(avg)}" stroke-width="1"/>')
    path.write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<rect width="100%" height="100%" fill="#101820"/><text x="36" y="38" fill="#f2f5f7" font-family="sans-serif" font-size="20">Idealized 3D ULA array-factor surface</text>
<text x="36" y="62" fill="#d9e2e8" font-family="sans-serif" font-size="13">Radius is normalized field magnitude; isotropic elements create a conical main-lobe sheet</text>
<g>{''.join(polylines)}</g><text x="36" y="730" fill="#d9e2e8" font-family="sans-serif" font-size="12">Gold: near peak · teal: main lobe · blue/gray: lower normalized field</text></svg>''')
