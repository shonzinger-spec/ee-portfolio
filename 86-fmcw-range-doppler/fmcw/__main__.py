from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

from .model import Config, Target, extract_peaks, generate_dechirped_cube, range_doppler, target_report
from .plots import write_range_doppler


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthetic FMCW range-Doppler simulator")
    parser.add_argument("--output", type=Path, default=Path("output"))
    parser.add_argument("--targets-json", help='target list, e.g. [[25,8,0.7],[52,-5,0.45]] as [range_m, closing_velocity_m_s, amplitude]')
    parser.add_argument("--seed", type=int, default=20261212)
    args = parser.parse_args()
    targets = Config().targets
    if args.targets_json is not None:
        try:
            targets = tuple(Target(float(r), float(v), float(a)) for r, v, a in json.loads(args.targets_json))
        except (ValueError, TypeError) as exc:
            parser.error(f"invalid target JSON: {exc}")
    cfg = Config(targets=targets, seed=args.seed)
    try:
        cfg.validate()
    except ValueError as exc:
        parser.error(str(exc))
    args.output.mkdir(parents=True, exist_ok=True)
    cube = generate_dechirped_cube(cfg)
    ranges, velocities, matrix = range_doppler(cube, cfg)
    detections = extract_peaks(ranges, velocities, matrix, cfg)
    with (args.output / "range_doppler.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("range_m", "closing_velocity_m_s", "normalized_amplitude", "relative_db"))
        maximum = max(max(row) for row in matrix)
        for ri, range_m in enumerate(ranges):
            for di, velocity in enumerate(velocities):
                value = matrix[ri][di]
                relative_db = 20.0 * math.log10(max(value / max(maximum, 1e-30), 1e-30))
                writer.writerow((range_m, velocity, value, relative_db))
    with (args.output / "detections.csv").open("w", newline="") as f:
        fields = ("range_bin", "doppler_bin", "range_m", "closing_velocity_m_s", "normalized_amplitude", "relative_level_db", "above_threshold_db")
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(detections)
    with (args.output / "raw_if_preview.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("sample_index", "time_s", "i", "q"))
        for i, value in enumerate(cube[0][:128]):
            writer.writerow((i, i / cfg.sample_rate_hz, value.real, value.imag))
    report = {
        "carrier_hz": cfg.carrier_hz,
        "bandwidth_hz": cfg.bandwidth_hz,
        "chirp_duration_s": cfg.chirp_duration_s,
        "slope_hz_per_s": cfg.slope_hz_per_s,
        "sample_rate_hz": cfg.sample_rate_hz,
        "samples_per_chirp": cfg.samples_per_chirp,
        "chirp_count": cfg.chirps,
        "range_resolution_m": cfg.range_resolution_m,
        "range_bin_spacing_m": cfg.range_bin_spacing_m,
        "velocity_bin_spacing_m_s": cfg.velocity_bin_spacing_m_s,
        "max_unambiguous_range_m": cfg.max_unambiguous_range_m,
        "max_unambiguous_velocity_m_s": cfg.max_unambiguous_velocity_m_s,
        "noise_std_complex_magnitude": cfg.noise_std,
        "random_seed": cfg.seed,
        "false_alarms_per_map": cfg.false_alarms_per_map,
        "targets": target_report(detections, cfg),
        "detections": detections,
        "model_scope": "synthetic dechirped complex IF; narrowband independent fast-time beat and slow-time Doppler tones",
        "limitations": ["no RF carrier-rate sampling", "no range migration", "no chirp-to-chirp phase noise", "no clutter, multipath, or antenna; noise is equal everywhere", "target amplitude is set directly and does not fall with distance"],
    }
    (args.output / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    write_range_doppler(args.output / "range_doppler.svg", ranges, velocities, matrix, cfg)
    print(json.dumps(report, indent=2))
    for t in report["targets"]:
        if not t["detected"]:
            print(f"WARNING: target at {t['range_m']:g} m was not found")
        elif t["velocity_folded"]:
            print(f"WARNING: target at {t['range_m']:g} m closes at {t['closing_velocity_m_s']:g} m/s but shows {t['shown_velocity_m_s']:.2f} m/s")


if __name__ == "__main__":
    main()
