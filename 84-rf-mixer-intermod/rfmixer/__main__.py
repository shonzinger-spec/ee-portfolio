from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

from .model import Config, products, summary, DEFAULT_COEFFICIENTS
from .plots import write_spectrum_plot


def main() -> None:
    parser = argparse.ArgumentParser(description="Two-tone RF mixer polynomial spur mapper")
    parser.add_argument("--output", type=Path, default=Path("output"))
    parser.add_argument("--rf-ghz", type=float, default=2.45)
    parser.add_argument("--lo-ghz", type=float, default=2.40)
    parser.add_argument("--rf-vpeak", type=float, default=0.20)
    parser.add_argument("--lo-vpeak", type=float, default=0.20)
    parser.add_argument("--if-low-mhz", type=float, default=40.0)
    parser.add_argument("--if-high-mhz", type=float, default=160.0)
    parser.add_argument("--coefficients", help="comma-separated a1..a7 in V^(1-k); omitted uses illustrative defaults")
    args = parser.parse_args()
    coefficients = DEFAULT_COEFFICIENTS
    if args.coefficients:
        values = tuple(float(x.strip()) for x in args.coefficients.split(","))
        if len(values) != 7:
            parser.error("--coefficients requires seven comma-separated values a1 through a7")
        coefficients = (0.0, *values)
    cfg = Config(rf_hz=args.rf_ghz * 1e9, lo_hz=args.lo_ghz * 1e9,
                 rf_vpeak_v=args.rf_vpeak, lo_vpeak_v=args.lo_vpeak,
                 if_low_hz=args.if_low_mhz * 1e6, if_high_hz=args.if_high_mhz * 1e6,
                 coefficients_v_per_v_order=coefficients)
    cfg.validate()
    lines = products(cfg)
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "products.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("frequency_hz", "frequency_mhz", "peak_voltage_v", "peak_dbv", "polynomial_orders", "mixing_terms", "in_if_band", "desired_if", "in_band_spur"))
        for p in lines:
            writer.writerow((p.frequency_hz, p.frequency_hz/1e6, p.peak_voltage_v, p.peak_dbv,
                             ",".join(map(str, p.orders)), ";".join(p.mixing_terms), p.in_if_band, p.desired_if, p.in_band_spur))
    data = summary(cfg)
    data["polynomial_coefficients_v_per_v_order"] = list(cfg.coefficients_v_per_v_order)
    data["coefficient_status"] = "illustrative, not fitted to a physical mixer"
    data["model_scope"] = "memoryless two-tone polynomial; ideal frequency products, no device/filter/noise model"
    (args.output / "summary.json").write_text(json.dumps(data, indent=2) + "\n")
    write_spectrum_plot(args.output / "spectrum.svg", cfg, lines)
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
