from __future__ import annotations

import math
from pathlib import Path

from .model import Config


def _heat_color(db: float) -> str:
    fraction = max(0.0, min(1.0, (db + 45.0) / 45.0))
    if fraction < 0.5:
        t = fraction * 2.0
        r, g, b = int(8 + 22*t), int(24 + 125*t), int(82 + 145*t)
    else:
        t = (fraction - 0.5) * 2.0
        r, g, b = int(30 + 225*t), int(149 + 92*t), int(227 - 163*t)
    return f"#{r:02x}{g:02x}{b:02x}"


def write_range_doppler(path: Path, ranges: list[float], velocities: list[float],
                        matrix: list[list[float]], cfg: Config) -> None:
    width, height = 1000, 690
    left, right, top, bottom = 100, 960, 80, 610
    max_value = max(max(row) for row in matrix)
    # Display every other range bin for a legible and compact SVG. CSV remains full resolution.
    range_indices = list(range(0, len(ranges), 2))
    cell_w = (right - left) / max(1, len(range_indices))
    cell_h = (bottom - top) / max(1, len(velocities))
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="#101820"/>',
             '<text x="36" y="34" fill="#f2f5f7" font-family="sans-serif" font-size="20">Synthetic FMCW Range–Doppler Map</text>',
             f'<text x="36" y="56" fill="#d9e2e8" font-family="sans-serif" font-size="12">Color: normalized amplitude, 0 to -45 dB · {cfg.chirps} chirps × {cfg.samples_per_chirp} IF samples</text>']
    for di, velocity in enumerate(velocities):
        y = bottom - (di + 1) * cell_h
        for ci, ri in enumerate(range_indices):
            value = matrix[ri][di]
            db = 20 * math.log10(max(value / max(max_value, 1e-30), 1e-30))
            x = left + ci * cell_w
            parts.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{cell_w+0.2:.2f}" height="{cell_h+0.2:.2f}" fill="{_heat_color(db)}"/>')
    for rng in (0.0, cfg.max_unambiguous_range_m / 2, cfg.max_unambiguous_range_m):
        x = left + rng / max(ranges[-1], 1e-30) * (right-left)
        parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{bottom}" stroke="#d9e2e8" opacity=".4"/><text x="{x:.1f}" y="{bottom+20}" text-anchor="middle" fill="#d9e2e8" font-family="sans-serif" font-size="11">{rng:.1f}</text>')
    for v in (velocities[0], 0.0, velocities[-1]):
        y = bottom - (v - velocities[0]) / max(velocities[-1] - velocities[0], 1e-30) * (bottom-top)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" stroke="#d9e2e8" opacity=".4"/><text x="{left-10}" y="{y+4:.1f}" text-anchor="end" fill="#d9e2e8" font-family="sans-serif" font-size="11">{v:.1f}</text>')
    parts.append(f'<text x="{(left+right)/2}" y="{height-32}" text-anchor="middle" fill="#d9e2e8" font-family="sans-serif" font-size="14">Range (m) · displayed at 2× bin decimation</text>')
    parts.append(f'<text x="24" y="{(top+bottom)/2}" transform="rotate(-90 24 {(top+bottom)/2})" text-anchor="middle" fill="#d9e2e8" font-family="sans-serif" font-size="14">Closing velocity (m/s)</text></svg>')
    path.write_text("\n".join(parts))
