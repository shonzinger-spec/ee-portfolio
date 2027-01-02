from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import read_csv, read_wrdata, write_report
from .model import analyze


def main() -> None:
    parser = argparse.ArgumentParser(description="Reflection per frequency from a repeating SPICE voltage and current record.")
    parser.add_argument("--input", type=Path, default=Path("output/capacitive_breakout.wrdata"))
    parser.add_argument("--out", type=Path, default=Path("output/analysis"))
    parser.add_argument("--period", type=float, default=2e-9, help="period of the signal in seconds")
    parser.add_argument("--z0", type=float, default=50.0)
    parser.add_argument("--vswr-limit", type=float, default=2.0)
    parser.add_argument("--min-incident", type=float, default=0.01, help="leave out frequencies weaker than this share of the strongest")
    args = parser.parse_args()
    try:
        waveform = (read_csv if args.input.suffix.lower() == ".csv" else read_wrdata)(args.input)
        result = analyze(waveform, args.period, args.z0, args.vswr_limit, args.min_incident)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(write_report(result, args.out), indent=2))


if __name__ == "__main__":
    main()
