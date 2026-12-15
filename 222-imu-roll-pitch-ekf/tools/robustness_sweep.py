"""Run the seeded EKF check over multiple rates/seeds and write a CSV summary."""

import csv
from pathlib import Path
import sys

project_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project_root))

from imu_ekf import EKFConfig
from imu_ekf.simulation import SimulationConfig, run_validation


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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
