from __future__ import annotations

import argparse
import csv
from pathlib import Path

from .model import Config, voltage_profile


def write_map(path: Path, points, summary: dict[str, float], cfg: Config) -> None:
    xs = sorted({p.x_m for p in points}); ys = sorted({p.y_m for p in points})
    width, height, left, top = 1040, 640, 90, 70
    span_x, span_y = xs[-1] - xs[0], ys[-1] - ys[0]
    cell_w, cell_h = 312 / len(xs), 412 / len(ys)
    touch_max = max(p.touch_v for p in points if p.touch_v is not None) or 1
    step_max = max(p.step_v for p in points) or 1
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<rect width="100%" height="100%" fill="white"/>',
           '<text x="20" y="25" font-family="sans-serif" font-size="17">Ground-grid voltage screening map — simplified model</text>']
    panels = [("Estimated touch voltage (V)", "touch_v", touch_max, left),
              ("Estimated 1 m step voltage (V)", "step_v", step_max, left + 470)]
    for title, field, vmax, x0 in panels:
        svg.append(f'<text x="{x0}" y="{top-12}" font-family="sans-serif" font-size="13">{title}</text>')
        for p in points:
            value = getattr(p, field)
            if value is None:
                continue
            ratio = min(1.0, value / vmax)
            if field == "touch_v":
                color = f"#{round(255*ratio):02x}{round(245*(1-ratio)):02x}40"
            else:
                color = f"#40{round(245*(1-ratio)):02x}{round(255*ratio):02x}"
            x = x0 + (p.x_m - xs[0]) / span_x * (312 - cell_w)
            y = top + (ys[-1] - p.y_m) / span_y * (412 - cell_h)
            svg.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell_w+.2:.2f}" height="{cell_h+.2:.2f}" fill="{color}"/>')
        svg.append(f'<rect x="{x0}" y="{top}" width="312" height="412" fill="none" stroke="#222"/>')
        # Dashed outline: edge of the buried grid.
        sx, sy = (312 - cell_w) / span_x, (412 - cell_h) / span_y
        svg.append(f'<rect x="{x0 - xs[0]*sx + cell_w/2:.1f}" y="{top + (ys[-1]-cfg.grid_length_m)*sy + cell_h/2:.1f}" '
                   f'width="{cfg.grid_width_m*sx:.1f}" height="{cfg.grid_length_m*sy:.1f}" fill="none" stroke="#fff" stroke-width="2" stroke-dasharray="6 4"/>')
        peak = "estimated_max_touch_v" if field == "touch_v" else "estimated_max_step_v"
        limit = summary["tolerable_touch_50_or_70kg_v"] if field == "touch_v" else summary["tolerable_step_50_or_70kg_v"]
        svg.append(f'<text x="{x0}" y="{top+435}" font-family="sans-serif" font-size="11">Max {summary[peak]:.1f} V / threshold {limit:.1f} V (not compliance validation)</text>')
    svg += [f'<text x="{left}" y="{height-12}" font-family="sans-serif" font-size="11">Grid area {cfg.grid_width_m:g} m × {cfg.grid_length_m:g} m; dashed line = grid edge; synthetic current distribution</text>', '</svg>']
    path.write_text("\n".join(svg)+"\n")


def run(out: Path, cfg: Config) -> dict[str, float]:
    points, summary = voltage_profile(cfg)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "surface_profile.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["x_m", "y_m", "surface_potential_v", "estimated_touch_v", "estimated_step_1m_v"])
        writer.writerows([[f"{p.x_m:.3f}", f"{p.y_m:.3f}", f"{p.surface_potential_v:.6f}", "" if p.touch_v is None else f"{p.touch_v:.6f}", f"{p.step_v:.6f}"] for p in points])
    (out / "summary.csv").write_text("metric,value\n" + "".join(f"{k},{v:.9g}\n" for k, v in summary.items()))
    write_map(out / "grounding_map.svg", points, summary, cfg)
    return summary


def main() -> None:
    p = argparse.ArgumentParser(description="Generate a simplified ground-grid voltage screening map.")
    p.add_argument("--out", type=Path, default=Path("output"))
    p.add_argument("--fault-current-a", type=float, default=25_000)
    p.add_argument("--split-factor", type=float, default=0.60)
    p.add_argument("--duration-s", type=float, default=0.5)
    args = p.parse_args()
    cfg = Config(fault_current_a=args.fault_current_a, grid_current_split_factor=args.split_factor,
                 fault_duration_s=args.duration_s)
    result = run(args.out, cfg)
    for key, value in result.items(): print(f"{key}: {value:.6g}")


if __name__ == "__main__": main()
