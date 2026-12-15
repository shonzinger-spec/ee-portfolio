"""Run a switching surge case and export Bergeron traveling-wave artifacts."""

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
    array_keys = ("time_s", "breaker_closed", "source_emf_kv", "source_current_ka",
                  "load_voltage_kv", "load_current_ka", "phase_to_phase_voltage_kv")
    arrays = {key: result.pop(key) for key in array_keys}
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    with (out / "wave_trace.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_s", "breaker_closed", "source_emf_a_kv", "source_current_a_ka",
                         "remote_v_a_kv", "remote_v_b_kv", "remote_v_c_kv",
                         "remote_v_ab_kv", "remote_v_bc_kv", "remote_v_ca_kv",
                         "remote_i_a_ka", "remote_i_b_ka", "remote_i_c_ka"])
        for i, time in enumerate(arrays["time_s"]):
            writer.writerow([f"{time:.8f}", int(arrays["breaker_closed"][i]),
                f"{arrays['source_emf_kv'][i,0]:.6f}", f"{arrays['source_current_ka'][i,0]:.6f}",
                *[f"{value:.6f}" for value in arrays["load_voltage_kv"][i]],
                *[f"{value:.6f}" for value in arrays["phase_to_phase_voltage_kv"][i]],
                *[f"{value:.6f}" for value in arrays["load_current_ka"][i]]])
    _write_plot(out / "surge_plot.svg", arrays, result)
    print(json.dumps(result, indent=2))


def _write_plot(path: Path, arrays: dict, summary: dict) -> None:
    width, height, left, right, top, bottom = 900, 500, 75, 25, 48, 48
    t = arrays["time_s"]
    values = arrays["load_voltage_kv"][:, 0]
    peak = max(float(np.max(np.abs(values))) * 1.08, 1.0)
    stride = max(1, len(t) // 1500)
    pts = []
    for i in range(0, len(t), stride):
        x = left + (width-left-right) * t[i] / t[-1]
        y = top + (peak - values[i]) / (2*peak) * (height-top-bottom)
        pts.append(f"{x:.1f},{y:.1f}")
    close_x = left + (width-left-right) * summary["breaker_close_time_s"] / t[-1]
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<rect width="100%" height="100%" fill="#111827"/>',
           f'<text x="{left}" y="28" fill="#f9fafb" font-family="sans-serif" font-size="18">{summary["scenario"]} — remote phase A</text>',
           f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#9ca3af"/>',
           f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#9ca3af"/>',
           f'<line x1="{close_x:.1f}" y1="{top}" x2="{close_x:.1f}" y2="{height-bottom}" stroke="#f97316" stroke-dasharray="5 4"/>',
           f'<polyline points="{" ".join(pts)}" fill="none" stroke="#60a5fa" stroke-width="2"/>',
           f'<text x="{left}" y="{height-15}" fill="#d1d5db" font-family="sans-serif">Time (s)</text>',
           f'<text x="14" y="{height/2}" fill="#d1d5db" font-family="sans-serif" transform="rotate(-90 14,{height/2})">Voltage (kV)</text>',
           f'<text x="{close_x+4:.1f}" y="{top+16}" fill="#f97316" font-family="sans-serif">breaker close</text>', '</svg>']
    path.write_text("\n".join(svg) + "\n")


if __name__ == "__main__":
    main()
