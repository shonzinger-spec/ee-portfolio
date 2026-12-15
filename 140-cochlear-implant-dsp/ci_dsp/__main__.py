"""Run a synthetic cochlear-implant DSP teaching scenario."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from .model import load_scenario, process_audio


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--output", default="output")
    args = parser.parse_args()
    scenario = load_scenario(args.scenario)
    result = process_audio(scenario.signal, scenario.config)
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    channels = result["channel_center_frequencies_hz"]
    frames = result["frame_end_times_s"]
    envelopes = result["envelopes"]
    selected = result["selected_channels"]
    levels = result["selected_levels_abstract_0_to_1"]
    events = result["events"]
    with (out / "envelopes.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["frame_end_s", *[f"band_{i}_envelope" for i in range(len(channels))]])
        writer.writerows([[f"{t:.7f}", *[f"{v:.9g}" for v in row]] for t, row in zip(frames, envelopes)])
    with (out / "events.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["abstract_event_time_s", "channel_index", "abstract_level_0_to_1", "frame_index"])
        writer.writerows([[f"{t:.9f}", int(ch), f"{level:.7f}", int(frame)] for t, ch, level, frame in events])
    summary = {
        "scenario": scenario.name,
        "sample_rate_hz": result["sample_rate_hz"],
        "frame_count": result["frame_count"],
        "channels": result["channel_count"],
        "selected_per_frame_max": result["selected_per_frame_max"],
        "mean_nonzero_bands_per_frame": float((envelopes > 0).sum(axis=1).mean()),
        "abstract_event_count": int(len(events)),
        "event_time_ordered": bool(len(events) < 2 or (events[1:, 0] >= events[:-1, 0]).all()),
        "output_warning": "Synthetic educational channel events only; no electrical stimulation parameters or clinical claims.",
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    _write_svg(out / "overview.svg", frames, channels, envelopes, selected, levels, scenario.name)
    ET.parse(out / "overview.svg")
    print(json.dumps(summary, indent=2))


def _write_svg(path: Path, times, centers, env, selected, levels, title: str) -> None:
    width, height, left, top, right, bottom = 900, 460, 70, 65, 25, 55
    max_time = float(times[-1]) if len(times) else 1.0
    max_freq = float(centers[-1])
    cell_w = (width-left-right) / max(1, len(times))
    cell_h = (height-top-bottom) / len(centers)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
             '<rect width="100%" height="100%" fill="#101827"/>',
             f'<text x="{left}" y="30" fill="#f8fafc" font-family="sans-serif" font-size="18">{title}</text>']
    peak = max(float(env.max()), 1e-12)
    for ti, t in enumerate(times):
        for ci, center in enumerate(centers):
            value = float(env[ti, ci]) / peak
            light = int(18 + 52 * value)
            color = f"#{20:02x}{max(25, light):02x}{max(50, light+45):02x}"
            if ci in selected[ti]:
                color = f"#{min(255,light+120):02x}{min(255,light+90):02x}55"
            x = left + ti * cell_w
            y = top + (len(centers)-1-ci) * cell_h
            parts.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{cell_w+0.4:.2f}" height="{cell_h+0.4:.2f}" fill="{color}"/>')
    parts.extend([f'<text x="{left}" y="{height-20}" fill="#cbd5e1" font-family="sans-serif">Frame-end time (s), 0–{max_time:.2f}</text>',
                  f'<text x="8" y="{top+12}" fill="#cbd5e1" font-family="sans-serif" font-size="12">{max_freq:.0f} Hz</text>',
                  f'<text x="8" y="{height-bottom}" fill="#cbd5e1" font-family="sans-serif" font-size="12">{centers[0]:.0f} Hz</text>',
                  '<text x="620" y="30" fill="#fbbf24" font-family="sans-serif" font-size="12">highlight = selected band; abstract level only</text>', '</svg>'])
    path.write_text("\n".join(parts) + "\n")


if __name__ == "__main__":
    main()
