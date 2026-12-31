from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .model import Config, simulate

COLUMNS = ("time_s", "secondary_peak_v", "output_v", "load_current_a", "input_current_a", "input_bus_v", "stage_min_v", "stage_max_v")


def main() -> None:
    parser = argparse.ArgumentParser(description="Switched ion-grid Cockcroft-Walton transient demo")
    parser.add_argument("--output", type=Path, default=Path("output"), help="directory for CSV, JSON and SVG artifacts")
    parser.add_argument("--load-ma", type=float, default=50.0, help="illustrative DC output load in mA")
    parser.add_argument("--duration-ms", type=float, default=40.0, help="simulation time in milliseconds")
    args = parser.parse_args()
    cfg = Config(load_current_a=args.load_ma / 1000.0, simulation_time_s=args.duration_ms / 1000.0)
    rows, detail, summary = simulate(cfg)
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "trace.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        writer.writerows([f"{getattr(row, name):.9g}" for name in COLUMNS] for row in rows)
    with (args.output / "last_periods.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("time_s", "secondary_v", "output_v", "input_bus_v"))
        writer.writerows([f"{v:.9g}" for v in row] for row in detail)
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    _write_svg(args.output / "waveforms.svg", rows, detail)
    print(json.dumps(summary, indent=2))


def _write_svg(path: Path, rows, detail) -> None:
    font = 'font-family="sans-serif" fill="#d9e2e8" font-size="13"'
    start = detail[0][0]
    panels = (("Output voltage during start-up (V)", "Time (ms)", [(r.time_s * 1e3, r.output_v) for r in rows], "#55d6be"),
              ("Secondary voltage, last three periods (V)", "Time (µs)", [((t - start) * 1e6, s) for t, s, _, _ in detail], "#f5b700"),
              ("Output ripple, last three periods (V)", "Time (µs)", [((t - start) * 1e6, o) for t, _, o, _ in detail], "#55d6be"))
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="780" viewBox="0 0 1100 780">',
           '<rect width="100%" height="100%" fill="#101820"/>',
           f'<text x="80" y="30" {font} font-weight="bold">Illustrative ion-grid supply: switched simulation</text>']
    for index, (title, axis, points, color) in enumerate(panels):
        left, right, top, bottom = 80, 1060, 75 + index * 240, 235 + index * 240
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        pad = max(0.05 * (y1 - y0), 1e-6)
        y0, y1 = y0 - pad, y1 + pad
        line = " ".join(f"{left + (x - x0) / (x1 - x0) * (right - left):.1f},{bottom - (y - y0) / (y1 - y0) * (bottom - top):.1f}"
                        for x, y in points)
        svg += [f'<text x="{left}" y="{top - 10}" {font}>{title}</text>',
                f'<path d="M{left} {top}V{bottom}H{right}" fill="none" stroke="#aab6bf"/>',
                f'<polyline fill="none" stroke="{color}" stroke-width="2" points="{line}"/>',
                f'<text x="{left - 8}" y="{top + 5}" text-anchor="end" {font}>{y1:.1f}</text>',
                f'<text x="{left - 8}" y="{bottom}" text-anchor="end" {font}>{y0:.1f}</text>',
                f'<text x="{(left + right) / 2}" y="{bottom + 20}" text-anchor="middle" {font}>{axis}</text>',
                f'<text x="{right}" y="{bottom + 20}" text-anchor="end" {font}>{x1:.0f}</text>']
    path.write_text("\n".join(svg) + "\n</svg>\n")


if __name__ == "__main__":
    main()
