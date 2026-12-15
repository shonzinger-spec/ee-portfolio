from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import read_csv, read_wrdata, write_report
from .model import analyze


def main() -> None:
    parser = argparse.ArgumentParser(description="Post-process SPICE transient V/I logs into rolling reflection and VSWR.")
    parser.add_argument("--input", type=Path, default=Path("output/capacitive_breakout.wrdata"))
    parser.add_argument("--format", choices=("auto", "csv", "wrdata"), default="auto")
    parser.add_argument("--out", type=Path, default=Path("output/analysis"))
    parser.add_argument("--z0", type=float, default=50.0)
    parser.add_argument("--window-samples", type=int, default=51)
    parser.add_argument("--vswr-limit", type=float, default=2.0)
    parser.add_argument("--min-incident-rms", type=float, default=1e-3)
    args = parser.parse_args()
    fmt = args.format if args.format != "auto" else ("csv" if args.input.suffix.lower() == ".csv" else "wrdata")
    waveform = read_csv(args.input) if fmt == "csv" else read_wrdata(args.input)
    result = analyze(waveform, args.z0, args.window_samples, args.vswr_limit, args.min_incident_rms)
    print(json.dumps(write_report(result, args.out), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
