from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .dsp import DetectorConfig, detect, generate_signal, iq_demodulate
from .plot import plot_result


def main() -> None:
    parser = argparse.ArgumentParser(description="Demodulate a synthetic ultrasonic infusion-line signal")
    parser.add_argument("--output", type=Path, required=True, help="demodulated feature CSV")
    parser.add_argument("--plot", type=Path, required=True, help="feature and detector score PNG")
    args = parser.parse_args()
    config = DetectorConfig()
    _, raw = generate_signal(config)
    features = iq_demodulate(raw, config)
    result = detect(features, config)
    stride = 100
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["time_s", "i", "q", "amplitude", "phase_rad", "score", "alarm"])
        for i in range(0, len(features["time_s"]), stride):
            writer.writerow([features[k][i] for k in ("time_s", "i", "q", "amplitude", "phase_rad")] +
                            [result["score"][i], bool(result["alarm"][i])])
    plot_result(features, result, config, args.plot)
    print(json.dumps({"first_alarm_s": result["first_alarm_s"], "alarm_duration_s": result["alarm_s"],
                      "first_cause": result["first_cause"], "reference_ok": result["reference_ok"],
                      "baseline_amplitude": result["baseline_amplitude"],
                      "amplitude_sigma": result["amplitude_sigma"],
                      "phase_sigma_rad": result["phase_sigma_rad"]}, indent=2))
    if result["first_alarm_s"] is None:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
