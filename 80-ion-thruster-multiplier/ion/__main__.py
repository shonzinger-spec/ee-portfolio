from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .model import Config, simulate


def main() -> None:
    parser = argparse.ArgumentParser(description="Reduced-order ion-grid Cockcroft-Walton transient demo")
    parser.add_argument("--output", type=Path, default=Path("output"), help="directory for CSV, JSON and SVG artifacts")
    parser.add_argument("--load-ma", type=float, default=50.0, help="illustrative DC output load in mA")
    parser.add_argument("--duration-ms", type=float, default=40.0, help="simulation time in milliseconds")
    args = parser.parse_args()
    cfg = Config(load_current_a=args.load_ma / 1000.0, simulation_time_s=args.duration_ms / 1000.0)
    rows, summary = simulate(cfg)
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "trace.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("time_s", "secondary_v", "output_v", "load_current_a", "input_current_a", "input_bus_v", "stage_min_v", "stage_max_v"))
        for row in rows:
            writer.writerow((row.time_s, row.secondary_v, row.output_v, row.load_current_a, row.input_current_a, row.input_bus_v, row.stage_min_v, row.stage_max_v))
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    _write_svg(args.output / "waveforms.svg", rows)
    print(json.dumps(summary, indent=2))


def _write_svg(path: Path, rows) -> None:
    width, height, margin = 1100, 560, 64
    left, right = margin, width - margin
    top, bottom = margin, height - margin
    t0, t1 = rows[0].time_s, rows[-1].time_s
    vmin = min(r.output_v for r in rows)
    vmax = max(r.output_v for r in rows)
    pad = max(1.0, (vmax - vmin) * 0.15)
    vmin, vmax = vmin - pad, vmax + pad
    x = lambda t: left + (t - t0) / max(t1 - t0, 1e-12) * (right - left)
    y = lambda v: bottom - (v - vmin) / (vmax - vmin) * (bottom - top)
    points = " ".join(f"{x(r.time_s):.2f},{y(r.output_v):.2f}" for r in rows)
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<rect width="100%" height="100%" fill="#101820"/><text x="{left}" y="30" fill="#f2f5f7" font-family="sans-serif" font-size="20">Illustrative ion-grid voltage transient (reduced-order model)</text>
<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" stroke="#aab6bf"/><line x1="{left}" y1="{top}" x2="{left}" y2="{bottom}" stroke="#aab6bf"/>
<polyline fill="none" stroke="#55d6be" stroke-width="2" points="{points}"/>
<text x="{(left+right)/2}" y="{height-18}" text-anchor="middle" fill="#d9e2e8" font-family="sans-serif" font-size="14">Time (s)</text>
<text x="18" y="{(top+bottom)/2}" transform="rotate(-90 18 {(top+bottom)/2})" text-anchor="middle" fill="#d9e2e8" font-family="sans-serif" font-size="14">Output voltage (V)</text>
<text x="{left-8}" y="{top+4}" text-anchor="end" fill="#d9e2e8" font-family="sans-serif" font-size="12">{vmax:.1f}</text><text x="{left-8}" y="{bottom}" text-anchor="end" fill="#d9e2e8" font-family="sans-serif" font-size="12">{vmin:.1f}</text>
<text x="{right}" y="{bottom+24}" text-anchor="end" fill="#d9e2e8" font-family="sans-serif" font-size="12">{t1:.4f}</text></svg>'''
    path.write_text(svg)


if __name__ == "__main__":
    main()
