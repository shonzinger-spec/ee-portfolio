"""Run the synthetic PK/PD loop and export safety/tracking artifacts."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from .model import load_scenario, simulate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--output", default="output")
    args = parser.parse_args()
    result = simulate(load_scenario(args.scenario))
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    keys = ("time_s", "central_au", "peripheral_au", "effect_site_au", "true_bis",
            "measured_bis", "monitor_valid", "command_normalized", "cumulative_input_au_s",
            "latched_trace", "reason_trace")
    arrays = {key: result.pop(key) for key in keys}
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    with (out / "controller_trace.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_s", "central_au", "peripheral_au", "effect_site_au", "true_bis",
                         "measured_bis", "monitor_valid", "command_normalized",
                         "cumulative_input_au_s", "safety_latched", "latch_reason"])
        for i, time in enumerate(arrays["time_s"]):
            m = arrays["measured_bis"][i]
            writer.writerow([f"{time:.3f}", f"{arrays['central_au'][i]:.7f}",
                f"{arrays['peripheral_au'][i]:.7f}", f"{arrays['effect_site_au'][i]:.7f}",
                f"{arrays['true_bis'][i]:.4f}", "" if not np.isfinite(m) else f"{m:.4f}",
                int(arrays["monitor_valid"][i]), f"{arrays['command_normalized'][i]:.6f}",
                f"{arrays['cumulative_input_au_s'][i]:.6f}", int(arrays["latched_trace"][i]),
                arrays["reason_trace"][i]])
    _write_plot(out / "loop_plot.svg", arrays, result)
    print(json.dumps(result, indent=2))


def _write_plot(path: Path, arrays: dict, summary: dict) -> None:
    width, height, left, right, top, bottom = 900, 540, 80, 35, 52, 55
    t = arrays["time_s"]
    stride = max(1, len(t) // 1400)
    pts_bis, pts_cmd = [], []
    for i in range(0, len(t), stride):
        x = left + (width-left-right) * t[i] / t[-1]
        y_bis = top + (100 - arrays["true_bis"][i]) / 100 * (height-top-bottom)
        y_cmd = height-bottom - arrays["command_normalized"][i] * (height-top-bottom)
        pts_bis.append(f"{x:.1f},{y_bis:.1f}")
        pts_cmd.append(f"{x:.1f},{y_cmd:.1f}")
    target_y = top + (100-summary["target_bis"]) / 100 * (height-top-bottom)
    dropout_start = summary.get("sensor_dropout_start_s")
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<rect width="100%" height="100%" fill="#111827"/>',
           f'<text x="{left}" y="28" fill="#f9fafb" font-family="sans-serif" font-size="18">{summary["scenario"]}</text>',
           f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#9ca3af"/>',
           f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#9ca3af"/>',
           f'<line x1="{left}" y1="{target_y:.1f}" x2="{width-right}" y2="{target_y:.1f}" stroke="#a78bfa" stroke-dasharray="4 4"/>',
           f'<polyline points="{" ".join(pts_bis)}" fill="none" stroke="#60a5fa" stroke-width="2"/>',
           f'<polyline points="{" ".join(pts_cmd)}" fill="none" stroke="#34d399" stroke-width="2"/>']
    if dropout_start is not None:
        x = left + (width-left-right) * dropout_start / t[-1]
        end_x = left + (width-left-right) * summary["sensor_dropout_end_s"] / t[-1]
        svg.append(f'<rect x="{x:.1f}" y="{top}" width="{end_x-x:.1f}" height="{height-top-bottom}" fill="#ef4444" opacity="0.16"/>')
    if summary["sensor_freeze_start_s"] is not None:
        x = left + (width-left-right) * summary["sensor_freeze_start_s"] / t[-1]
        svg.append(f'<rect x="{x:.1f}" y="{top}" width="{width-right-x:.1f}" height="{height-top-bottom}" fill="#f59e0b" opacity="0.12"/>')
    svg.extend([f'<text x="{left}" y="{height-19}" fill="#d1d5db" font-family="sans-serif">Time (s)</text>',
        f'<text x="12" y="{height/2}" fill="#60a5fa" font-family="sans-serif" transform="rotate(-90 12,{height/2})">Synthetic BIS</text>',
        f'<text x="{width-205}" y="{top+18}" fill="#34d399" font-family="sans-serif">normalized command</text>',
        f'<text x="{left+8}" y="{target_y-5:.1f}" fill="#a78bfa" font-family="sans-serif">synthetic target {summary["target_bis"]:.0f}</text>',
        '</svg>'])
    path.write_text("\n".join(svg) + "\n")


if __name__ == "__main__":
    main()
