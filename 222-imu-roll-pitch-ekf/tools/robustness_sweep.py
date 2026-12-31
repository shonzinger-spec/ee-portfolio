"""Run the seeded EKF check over several rates, seeds and maneuvers and write CSV summaries."""

import csv
from pathlib import Path
import sys

project_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project_root))

from imu_ekf import EKFConfig
from imu_ekf.simulation import MANEUVERS, SimulationConfig, run_maneuver, run_validation


def main() -> int:
    rates_hz = (50.0, 100.0, 200.0)
    seeds = (1, 42, 888)
    destination = Path(__file__).resolve().parents[1] / "docs" / "robustness.csv"
    rows = []
    for rate_hz in rates_hz:
        for seed in seeds:
            _, metrics, _, _, _ = run_validation(
                SimulationConfig(sample_rate_hz=rate_hz, duration_s=25.0, seed=seed, vibration_frequency_hz=18.0),
                EKFConfig(),
            )
            if metrics["ekf_tilt_rmse_deg"] >= min(
                metrics["accelerometer_only_tilt_rmse_deg"],
                metrics["gyro_only_tilt_rmse_deg"],
            ):
                raise SystemExit(f"EKF did not beat both baselines at rate={rate_hz} seed={seed}")
            rows.append({"sample_rate_hz": rate_hz, "seed": seed, **metrics})
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"cases={len(rows)} output={destination}")
    for row in rows:
        print(" ".join(f"{key}={row[key]:.4f}" if isinstance(row[key], float)
                       else f"{key}={row[key]}" for key in (
                           "sample_rate_hz", "seed", "ekf_tilt_rmse_deg",
                           "accelerometer_only_tilt_rmse_deg", "gyro_only_tilt_rmse_deg")))

    maneuvers = []
    for name, settings in MANEUVERS.items():
        runs = [run_maneuver(seed=seed, **settings) for seed in seeds]
        maneuvers.append({
            "maneuver": name,
            # The first second is left out: the filter is still finding level.
            "worst_error_deg": round(max(float(run["tilt_error_deg"][100:].max()) for run in runs), 2),
            "largest_claimed_std_deg": round(max(float(run["claimed_std_deg"][100:].max()) for run in runs), 2),
            "error_in_last_5_s_deg": round(max(float(run["tilt_error_deg"][-500:].max()) for run in runs), 2),
        })
    with destination.with_name("maneuvers.csv").open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(maneuvers[0]))
        writer.writeheader()
        writer.writerows(maneuvers)
    for row in maneuvers:
        print(" ".join(f"{key}={value}" for key, value in row.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
