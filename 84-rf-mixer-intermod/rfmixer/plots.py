from __future__ import annotations

import math
from pathlib import Path

from .model import Config, Product


def write_spectrum_plot(path: Path, cfg: Config, lines: list[Product]) -> None:
    width, height = 1180, 720
    x0, x1 = 105, 1145
    panels = ((95, 330, "All positive-frequency products — logarithmic frequency axis"),
              (440, 650, "Configured IF band — linear frequency axis"))
    floor_db, ceiling_db = -240.0, 0.0
    positive = [line for line in lines if line.frequency_hz > 0]
    max_freq = max((line.frequency_hz for line in positive), default=cfg.rf_hz)
    min_freq = max(min((line.frequency_hz for line in positive), default=1e6), 1e3)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<rect width="100%" height="100%" fill="#101820"/>',
           '<text x="36" y="38" fill="#f2f5f7" font-family="sans-serif" font-size="20">Two-tone polynomial mixer — output spur map</text>']
    for panel_index, (top, bottom, title) in enumerate(panels):
        svg.append(f'<text x="{x0}" y="{top-16}" fill="#e8eef2" font-family="sans-serif" font-size="14">{title}</text>')
        for db in (0, -40, -80, -120, -160, -200, -240):
            yy = bottom - (db - floor_db) / (ceiling_db - floor_db) * (bottom - top)
            svg.append(f'<line x1="{x0}" y1="{yy:.1f}" x2="{x1}" y2="{yy:.1f}" stroke="#34424b"/><text x="{x0-10}" y="{yy+4:.1f}" text-anchor="end" fill="#d9e2e8" font-family="sans-serif" font-size="10">{db}</text>')
        if panel_index == 0:
            lmin, lmax = math.log10(min_freq), math.log10(max_freq)
            xmap = lambda f: x0 + (math.log10(max(f, min_freq)) - lmin) / max(lmax - lmin, 1e-12) * (x1-x0)
            band_left = max(min_freq, cfg.if_low_hz)
            band_right = min(max_freq, cfg.if_high_hz)
            if band_right > band_left:
                svg.append(f'<rect x="{xmap(band_left):.1f}" y="{top}" width="{xmap(band_right)-xmap(band_left):.1f}" height="{bottom-top}" fill="#ffc857" opacity="0.12"/>')
        else:
            low, high = cfg.if_low_hz, cfg.if_high_hz
            xmap = lambda f: x0 + (f-low) / max(high-low, 1e-12) * (x1-x0)
            svg.append(f'<rect x="{x0}" y="{top}" width="{x1-x0}" height="{bottom-top}" fill="#ffc857" opacity="0.06"/>')
        for line in positive:
            if panel_index == 1 and not line.in_if_band:
                continue
            xx = xmap(line.frequency_hz)
            if not x0 <= xx <= x1:
                continue
            yy = bottom - (max(floor_db, min(ceiling_db, line.peak_dbv)) - floor_db) / (ceiling_db - floor_db) * (bottom-top)
            color = "#ff9f43" if line.interference_voltage_v else "#55d6be" if line.desired_if else ("#ff6b6b" if line.in_band_spur else "#5c91b5")
            svg.append(f'<line x1="{xx:.2f}" y1="{bottom}" x2="{xx:.2f}" y2="{yy:.2f}" stroke="{color}" stroke-width="2"/>')
        if panel_index == 0:
            labels = (min_freq, math.sqrt(min_freq*max_freq), max_freq)
            for f in labels:
                xx = xmap(f)
                svg.append(f'<text x="{xx:.1f}" y="{bottom+18}" text-anchor="middle" fill="#d9e2e8" font-family="sans-serif" font-size="10">{f/1e9:.4g} GHz</text>')
        else:
            for f in (cfg.if_low_hz, cfg.desired_if_hz, cfg.if_high_hz):
                if cfg.if_low_hz <= f <= cfg.if_high_hz:
                    xx=xmap(f)
                    svg.append(f'<text x="{xx:.1f}" y="{bottom+18}" text-anchor="middle" fill="#d9e2e8" font-family="sans-serif" font-size="10">{f/1e6:g} MHz</text>')
    svg.append(f'<text x="{(x0+x1)/2}" y="{height-20}" text-anchor="middle" fill="#d9e2e8" font-family="sans-serif" font-size="12">Peak output level (dBV). Green: desired IF · orange: desired IF with interference on top · red: other in-band lines · blue: outside IF band</text></svg>')
    path.write_text("\n".join(svg))
