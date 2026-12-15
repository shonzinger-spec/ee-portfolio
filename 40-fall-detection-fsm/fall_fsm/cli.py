from __future__ import annotations

import argparse
import json
from pathlib import Path

from .detector import DetectorConfig, classify, generate_scenario
from .plot import plot_scenarios


def main() -> None:
    parser = argparse.ArgumentParser(description="Run synthetic inertial fall-state scenarios")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--plot", type=Path, required=True)
    args = parser.parse_args()
    config = DetectorConfig()
    labels = {"fall": 1, "near_fall": 0, "sit_down": 0, "walking": 0, "device_drop": 0}
    reports = []
    series = {}
    for name, expected in labels.items():
        data = generate_scenario(name, config)
        result = classify(data, config)
        series[name] = (data, result)
        reports.append({"scenario": name, "expected_fall": bool(expected), "alarm": result["alarm"],
                        "alarm_time_s": result["alarm_time_s"], "impact_time_s": result["impact_time_s"],
                        "outcome": "TP" if expected and result["alarm"] else "FN" if expected else "FP" if result["alarm"] else "TN"})
    tp = sum(r["outcome"] == "TP" for r in reports); fp = sum(r["outcome"] == "FP" for r in reports)
    fn = sum(r["outcome"] == "FN" for r in reports); tn = sum(r["outcome"] == "TN" for r in reports)
    summary = {"config": config.__dict__, "scenarios": reports,
               "synthetic_confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
               "synthetic_sensitivity": tp / (tp + fn) if tp + fn else None,
               "synthetic_precision": tp / (tp + fp) if tp + fp else None,
               "synthetic_false_alarms_per_hour": fp / (len(labels) * config.duration_s / 3600)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2) + "\n")
    plot_scenarios(series, args.plot)
    print(json.dumps(summary["synthetic_confusion"], indent=2))
    print(f"synthetic false alarms/hour: {summary['synthetic_false_alarms_per_hour']:.1f}")


if __name__ == "__main__":
    main()
