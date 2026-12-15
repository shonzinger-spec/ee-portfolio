from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .plot import plot_charge
from .simulation import ChargerConfig, simulate


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a simulated nested-loop CC-CV charger")
    parser.add_argument("--config", type=Path, help="optional JSON config overriding defaults")
    parser.add_argument("--output", type=Path, required=True, help="CSV time-series output")
    parser.add_argument("--plot", type=Path, required=True, help="PNG summary plot output")
    args = parser.parse_args()
    config = ChargerConfig(**json.loads(args.config.read_text())) if args.config else ChargerConfig()
    result = simulate(config)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=result["samples"][0].keys())
        writer.writeheader(); writer.writerows(result["samples"])
    plot_charge(result, args.plot)
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
