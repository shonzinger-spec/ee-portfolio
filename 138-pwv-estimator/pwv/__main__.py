"""Run pulse transit-time estimation and export synthetic signal artifacts."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .model import analyze, load_scenario


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--output", default="output")
    args = parser.parse_args()
    result = analyze(load_scenario(args.scenario))
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    arrays = {key: result.pop(key) for key in (
        "time_s", "carotid", "ppg", "carotid_conditioned", "ppg_conditioned",
        "proximal_truth_s", "distal_truth_s",
        "proximal_feet_s", "distal_feet_s", "transit_times_s")}
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    prox = {int(round(t * result["sample_rate_hz"])) for t in arrays["proximal_feet_s"]}
    dist = {int(round(t * result["sample_rate_hz"])) for t in arrays["distal_feet_s"]}
    with (out / "wave_trace.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_s", "proximal_carotid_raw", "distal_femoral_ppg_raw",
                         "proximal_carotid_conditioned", "distal_femoral_ppg_conditioned",
                         "proximal_foot_detected", "distal_foot_detected"])
        for i, time in enumerate(arrays["time_s"]):
            writer.writerow([f"{time:.6f}", f"{arrays['carotid'][i]:.7f}",
                             f"{arrays['ppg'][i]:.7f}",
                             f"{arrays['carotid_conditioned'][i]:.7f}",
                             f"{arrays['ppg_conditioned'][i]:.7f}",
                             int(i in prox), int(i in dist)])
    _plot(out / "wave_plot.svg", arrays, result)
    print(json.dumps(result, indent=2))


def _plot(path: Path, arrays: dict, summary: dict) -> None:
    width, height, left, right, top, bottom = 960, 560, 75, 30, 45, 45
    show_to = min(8.0, float(arrays["time_s"][-1]))
    stop = int(show_to * summary["sample_rate_hz"])
    traces = [(arrays["carotid_conditioned"], arrays["proximal_feet_s"], "#60a5fa", "proximal carotid"),
              (arrays["ppg_conditioned"], arrays["distal_feet_s"], "#34d399", "distal femoral PPG")]
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<rect width="100%" height="100%" fill="#111827"/>',
           f'<text x="{left}" y="28" fill="#f9fafb" font-family="sans-serif" font-size="18">{summary["scenario"]}</text>']
    for row, (values, feet, color, label) in enumerate(traces):
        y_top = top + row * (height-top-bottom)/2
        y_bottom = y_top + (height-top-bottom)/2
        span = max(float(values[:stop].max()-values[:stop].min()), 1e-9)
        lo = float(values[:stop].min())
        stride = max(1, stop // 1500)
        points = []
        for i in range(0, stop, stride):
            x = left + (width-left-right) * arrays["time_s"][i] / show_to
            y = y_bottom - (values[i]-lo)/span*(y_bottom-y_top)*.78 - (y_bottom-y_top)*.1
            points.append(f"{x:.1f},{y:.1f}")
        svg.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{color}" stroke-width="1.5"/>')
        svg.append(f'<text x="{left+5}" y="{y_top+14:.1f}" fill="{color}" font-family="sans-serif">{label}</text>')
        for ft in feet:
            if ft <= show_to:
                x = left + (width-left-right) * ft / show_to
                svg.append(f'<line x1="{x:.1f}" y1="{y_top:.1f}" x2="{x:.1f}" y2="{y_bottom:.1f}" stroke="{color}" stroke-opacity=".35" stroke-dasharray="2 3"/>')
    svg.extend([f'<text x="{left}" y="{height-15}" fill="#d1d5db" font-family="sans-serif">Time (s) · dashed lines are interpolated pulse feet</text>', '</svg>'])
    path.write_text("\n".join(svg) + "\n")


if __name__ == "__main__":
    main()
