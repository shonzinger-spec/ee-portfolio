"""Execute the simulated maternal/fetal ECG separation pipeline."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .model import load_scenario, run_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--output", default="output")
    args = parser.parse_args()
    result = run_pipeline(load_scenario(args.scenario))
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    arrays = {key: result.pop(key) for key in (
        "time_s", "maternal_truth", "fetal_truth", "maternal_reference", "abdominal_mix",
        "maternal_ica_component", "fetal_ica_component", "lms_maternal_estimate", "fetal_clean",
        "fetal_truth_r_times_s", "maternal_truth_r_times_s")}
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    with (out / "separation_trace.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_s", "maternal_truth_synthetic", "fetal_truth_synthetic",
                         "maternal_reference", "abdominal_1", "abdominal_2", "abdominal_3",
                         "abdominal_4", "maternal_ica", "fetal_ica", "lms_estimated_maternal",
                         "fetal_ica_lms_clean"])
        for i, time in enumerate(arrays["time_s"]):
            writer.writerow([f"{time:.6f}", f"{arrays['maternal_truth'][i]:.6f}",
                f"{arrays['fetal_truth'][i]:.6f}", f"{arrays['maternal_reference'][i]:.6f}",
                *[f"{x:.6f}" for x in arrays["abdominal_mix"][i]],
                f"{arrays['maternal_ica_component'][i]:.6f}",
                f"{arrays['fetal_ica_component'][i]:.6f}",
                f"{arrays['lms_maternal_estimate'][i]:.6f}",
                f"{arrays['fetal_clean'][i]:.6f}"])
    _plot(out / "separation_plot.svg", arrays, result)
    print(json.dumps(result, indent=2))


def _plot(path: Path, arrays: dict, summary: dict) -> None:
    width, height, left, right, top, bottom = 960, 600, 70, 25, 45, 48
    fs = summary["sample_rate_hz"]
    show_until = min(5.0, arrays["time_s"][-1])
    stop = int(show_until * fs)
    traces = [(arrays["abdominal_mix"][:, 0], "#f97316", "abdominal mixture"),
              (arrays["maternal_ica_component"], "#a78bfa", "maternal estimate"),
              (arrays["fetal_clean"], "#34d399", "fetal estimate")]
    span = max(max(float(abs(x[:stop]).max()) for x, _, _ in traces), 1e-9)
    stride = max(1, stop // 1800)

    def polyline(values: list[str], color: str) -> str:
        return f'<polyline points="{" ".join(values)}" fill="none" stroke="{color}" stroke-width="1.5"/>'

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<rect width="100%" height="100%" fill="#111827"/>',
           f'<text x="{left}" y="28" fill="#f9fafb" font-family="sans-serif" font-size="18">{summary["scenario"]} — first {show_until:g} s</text>',
           f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#9ca3af"/>']
    for row, (trace, color, label) in enumerate(traces):
        points = []
        offset = top + (row + .5) * (height-top-bottom) / len(traces)
        amplitude = (height-top-bottom) / (len(traces) * 2.4)
        for i in range(0, stop, stride):
            x = left + (width-left-right) * arrays["time_s"][i] / show_until
            y = offset - trace[i] / span * amplitude
            points.append(f"{x:.1f},{y:.1f}")
        svg.append(polyline(points, color))
        svg.append(f'<text x="{left+4}" y="{offset-amplitude:.1f}" fill="{color}" font-family="sans-serif" font-size="12">{label}</text>')
    svg.extend([f'<text x="{left}" y="{height-15}" fill="#d1d5db" font-family="sans-serif">Time (s)</text>', '</svg>'])
    path.write_text("\n".join(svg) + "\n")


if __name__ == "__main__":
    main()
