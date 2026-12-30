"""Command-line runner for the educational distance relay model."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from .model import load_scenario, simulate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True, help="scenario JSON file")
    parser.add_argument("--output", default="output", help="directory for CSV, JSON, and SVG outputs")
    args = parser.parse_args()
    scenario = load_scenario(args.scenario)
    result = simulate(scenario)
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)

    arrays = {key: result.pop(key) for key in (
        "time_s", "voltage_v", "current_a", "voltage_phasor_v",
        "current_phasor_a", "impedance_ohm", "phasor_settled", "pickup_zone")}
    summary = {key: value for key, value in result.items()}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    with (out / "relay_trace.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_s", "va_v", "ia_a", "va_phasor_rms", "va_phasor_imag",
                         "ia_phasor_rms", "ia_phasor_imag", "z_r_ohm", "z_x_ohm", "phasor_settled", "pickup_zone"])
        for k, t in enumerate(arrays["time_s"]):
            vp, ip, z = arrays["voltage_phasor_v"][k, 0], arrays["current_phasor_a"][k, 0], arrays["impedance_ohm"][k]
            writer.writerow([f"{t:.9f}", f"{arrays['voltage_v'][k,0]:.6f}",
                f"{arrays['current_a'][k,0]:.6f}", _number(vp.real), _number(vp.imag),
                _number(ip.real), _number(ip.imag), _number(z.real), _number(z.imag),
                int(arrays["phasor_settled"][k]), int(arrays["pickup_zone"][k])])
    _write_rx_svg(out / "rx_plot.svg", arrays["impedance_ohm"], arrays["pickup_zone"],
                  summary["zones"], summary["scenario"])
    print(json.dumps(summary, indent=2))


def _number(v: float) -> str:
    return "" if not np.isfinite(v) else f"{v:.8f}"


def _write_rx_svg(path: Path, z: np.ndarray, pickup: np.ndarray,
                  zones: list[dict], title: str) -> None:
    width, height, margin = 760, 560, 65
    reaches = [complex(item["reach_ohm"]["r"], item["reach_ohm"]["x"]) for item in zones]
    extent = max(max(abs(reach) for reach in reaches) * 1.15, 1.0)
    scale = (width - 2 * margin) / (2 * extent)
    cx, cy = width / 2, height / 2

    def point(value: complex) -> tuple[float, float]:
        return cx + value.real * scale, cy - value.imag * scale

    def esc(s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="#111827"/>',
             f'<text x="{margin}" y="30" fill="#f9fafb" font-family="sans-serif" font-size="18">{esc(title)} — apparent impedance</text>']
    lines.extend([f'<line x1="{margin}" y1="{cy}" x2="{width-margin}" y2="{cy}" stroke="#6b7280"/>',
                  f'<line x1="{cx}" y1="{margin}" x2="{cx}" y2="{height-margin}" stroke="#6b7280"/>'])
    colors = ["#22c55e", "#f59e0b", "#ef4444"]
    for item, color in zip(zones, colors):
        reach = complex(item["reach_ohm"]["r"], item["reach_ohm"]["x"])
        x, y = point(reach / 2)
        rad = abs(reach) * scale / 2
        lines.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{rad:.2f}" fill="none" stroke="{color}" stroke-width="2"/>')
        lines.append(f'<text x="{x + 8:.2f}" y="{y - rad + 18:.2f}" fill="{color}" font-family="sans-serif" font-size="13">Zone {item["number"]}</text>')
    pts = []
    stride = max(1, len(z) // 900)
    for value in z[::stride]:
        if np.isfinite(value.real) and np.isfinite(value.imag):
            x, y = point(value)
            pts.append(f"{x:.2f},{y:.2f}")
    if pts:
        lines.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="#60a5fa" stroke-width="2"/>')
    lines.extend([f'<text x="{width/2-15}" y="{height-16}" fill="#d1d5db" font-family="sans-serif">R (ohm)</text>',
                  f'<text x="12" y="{height/2}" fill="#d1d5db" font-family="sans-serif" transform="rotate(-90 12,{height/2})">X (ohm)</text>',
                  '<text x="65" y="545" fill="#9ca3af" font-family="sans-serif" font-size="12">Blue: sliding one-cycle impedance estimate · mho circles shown forward</text>',
                  '</svg>'])
    path.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
