"""Run the reduced HVDC LCC link example and export artifacts."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .model import load_scenario, simulate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--output", default="output")
    args = parser.parse_args()
    result = simulate(load_scenario(args.scenario))
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    arrays = {key: result.pop(key) for key in (
        "time_s", "power_mw", "alpha_deg", "current_ka", "rectifier_vdc_kv",
        "inverter_vdc_kv", "negative_sequence_ratio", "phase_angle_disturbance_deg")}
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    with (out / "link_trace.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_s", "power_mw", "alpha_deg", "dc_current_ka",
                         "rectifier_vdc_kv", "inverter_counter_voltage_kv",
                         "negative_sequence_ratio_pct", "phase_angle_disturbance_deg"])
        for i, t in enumerate(arrays["time_s"]):
            writer.writerow([f"{t:.6f}", f"{arrays['power_mw'][i]:.6f}",
                f"{arrays['alpha_deg'][i]:.6f}", f"{arrays['current_ka'][i]:.6f}",
                f"{arrays['rectifier_vdc_kv'][i]:.6f}", f"{arrays['inverter_vdc_kv'][i]:.6f}",
                f"{100*arrays['negative_sequence_ratio'][i]:.6f}",
                f"{arrays['phase_angle_disturbance_deg'][i]:.6f}"])
    _write_plot(out / "control_plot.svg", arrays, result)
    print(json.dumps(result, indent=2))


def _write_plot(path: Path, arrays: dict, summary: dict) -> None:
    width, height, left, right, top, bottom = 900, 560, 80, 25, 45, 55
    t = arrays["time_s"]

    def polyline(values, low, high, color, y_top, y_bottom):
        span = max(high - low, 1e-9)
        stride = max(1, len(t) // 1200)
        points = []
        for ix in range(0, len(t), stride):
            x = left + (width - left - right) * t[ix] / t[-1]
            y = y_bottom - (values[ix] - low) / span * (y_bottom - y_top)
            points.append(f"{x:.1f},{y:.1f}")
        return f'<polyline points="{" ".join(points)}" fill="none" stroke="{color}" stroke-width="2"/>'

    p = arrays["power_mw"]
    a = arrays["alpha_deg"]
    p_low, p_high = min(0.0, float(p.min())), max(float(p.max()), summary["target_power_mw"] * 1.1)
    a_low, a_high = float(a.min() - 2), float(a.max() + 2)
    disturbance = summary["disturbance_start_s"]
    xdist = left + (width - left - right) * disturbance / t[-1]
    target_y = height-bottom - (summary["target_power_mw"] - p_low) / (p_high - p_low) * (height-bottom-top)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<rect width="100%" height="100%" fill="#111827"/>',
           f'<text x="{left}" y="28" fill="#f9fafb" font-family="sans-serif" font-size="18">{summary["scenario"]}</text>',
           f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#9ca3af"/>',
           f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#9ca3af"/>',
           f'<line x1="{left}" y1="{target_y:.1f}" x2="{width-right}" y2="{target_y:.1f}" stroke="#a78bfa" stroke-dasharray="4 4"/>',
           f'<line x1="{xdist:.1f}" y1="{top}" x2="{xdist:.1f}" y2="{height-bottom}" stroke="#f97316" stroke-dasharray="5 4"/>',
           polyline(p, p_low, p_high, "#60a5fa", top, height-bottom),
           polyline(a, a_low, a_high, "#34d399", top, height-bottom),
           f'<text x="{left}" y="{height-20}" fill="#d1d5db" font-family="sans-serif">Time (s)</text>',
           f'<text x="12" y="{height/2}" fill="#60a5fa" font-family="sans-serif" transform="rotate(-90 12,{height/2})">Power (MW)</text>',
           f'<text x="{width-160}" y="{top+18}" fill="#34d399" font-family="sans-serif">alpha (deg)</text>',
           f'<text x="{left+8}" y="{target_y-5:.1f}" fill="#a78bfa" font-family="sans-serif">target {summary["target_power_mw"]:.0f} MW</text>',
           f'<text x="{xdist+5:.1f}" y="{top+18}" fill="#f97316" font-family="sans-serif">phase step</text>',
           '</svg>']
    path.write_text("\n".join(svg) + "\n")


if __name__ == "__main__":
    main()
