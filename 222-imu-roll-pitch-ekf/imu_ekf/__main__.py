"""Run the default synthetic IMU validation and emit review artifacts."""

from pathlib import Path

from .simulation import write_validation_outputs


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    metrics = write_validation_outputs(root / "docs")
    print("synthetic_six_axis_imu_validation")
    for name, value in metrics.items():
        print(f"{name}={value:.6f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
