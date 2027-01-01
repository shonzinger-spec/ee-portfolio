from __future__ import annotations

import argparse
import csv
from pathlib import Path

from .model import Config, sensitivity, simulate, summarize


def write_heatmap(path: Path, times: list[float], temperatures: list[list[float]], cfg: Config) -> None:
    width, height, left, top, cell_w, cell_h = 1000, 490, 95, 50, 34, 6
    # Simulation samples are normally one minute apart; select one row per hour.
    per_hour = max(1, round(3600 / (times[1] - times[0]))) if len(times) > 1 else 1
    indices = list(range(0, len(times), per_hour))
    if indices[-1] != len(times) - 1:
        indices.append(len(times) - 1)
    shown = [temperatures[i] for i in indices]
    vmin, vmax = min(min(r) for r in shown), max(max(r) for r in shown)
    span = max(vmax - vmin, 1e-6)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<rect width="100%" height="100%" fill="white"/>',
           '<text x="24" y="25" font-family="sans-serif" font-size="17">Busway copper temperature</text>',
           f'<text x="{left}" y="{top-10}" font-family="sans-serif" font-size="11">Time (hour, sampled hourly) →</text>']
    for j, idx in enumerate(indices):
        hour = times[idx] / 3600
        x = left + j * cell_w
        svg.append(f'<text x="{x}" y="{top-1}" font-family="sans-serif" font-size="9">{hour:.0f}</text>')
    nodes_stride = max(1, round(cfg.nodes / 50))
    shown_nodes = list(range(0, cfg.nodes, nodes_stride))
    for r, node in enumerate(shown_nodes):
        y = top + r * cell_h
        if r % 10 == 0:
            svg.append(f'<text x="{left-32}" y="{y+6}" font-family="sans-serif" font-size="9">{node * cfg.dx_m:.0f} m</text>')
        for c, temp_row in enumerate(shown):
            value = temp_row[node]
            norm = min(1.0, max(0.0, (value - vmin) / span))
            red = round(245 * norm + 10)
            blue = round(245 * (1 - norm) + 10)
            x = left + c * cell_w
            svg.append(f'<rect x="{x}" y="{y}" width="{cell_w-1}" height="{cell_h-1}" fill="#{red:02x}55{blue:02x}"/>')
    svg += [f'<text x="20" y="{top + len(shown_nodes)*cell_h/2}" transform="rotate(-90 20 {top + len(shown_nodes)*cell_h/2})" text-anchor="middle" font-family="sans-serif">Position along busway (m)</text>',
            f'<text x="{left}" y="{height-18}" font-family="sans-serif" font-size="11">Temperature scale: {vmin:.1f}°C to {vmax:.1f}°C; illustrative model</text>',
            '</svg>']
    path.write_text("\n".join(svg)+"\n")


def run(out: Path, cfg: Config) -> dict[str, float]:
    times, temps, currents = simulate(cfg)
    out.mkdir(parents=True, exist_ok=True)
    trace_path = out / "temperature.csv"
    with trace_path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_s", *[f"temperature_node_{i}_c" for i in range(cfg.nodes)], *[f"current_node_{i}_a" for i in range(cfg.nodes)]])
        for t, temp, current in zip(times, temps, currents):
            writer.writerow([f"{t:.1f}", *[f"{v:.5f}" for v in temp], *[f"{v:.5f}" for v in current]])
    summary = summarize(times, temps, currents, cfg)
    (out / "summary.csv").write_text("metric,value\n" + "".join(f"{k},{v:.8g}\n" for k, v in summary.items()))
    write_heatmap(out / "temperature_heatmap.svg", times, temps, cfg)
    return summary


def main() -> None:
    p = argparse.ArgumentParser(description="Simulate transient 1D busway temperature distribution.")
    p.add_argument("--out", type=Path, default=Path("output"))
    p.add_argument("--duration-hours", type=float, default=24.0)
    p.add_argument("--dt", type=float, default=5.0)
    p.add_argument("--dx", type=float, default=0.5)
    args = p.parse_args()
    cfg = Config(duration_s=args.duration_hours * 3600, dt_s=args.dt, dx_m=args.dx)
    result = run(args.out, cfg)
    for key, value in result.items():
        print(f"{key}: {value:.6g}")
    rows = sensitivity(cfg)
    (args.out / "sensitivity.csv").write_text("case,peak_temperature_c\n" + "".join(f'"{name}",{peak:.1f}\n' for name, peak in rows))
    for name, peak in rows:
        print(f"{name}: peak {peak:.1f} C")


if __name__ == "__main__":
    main()
