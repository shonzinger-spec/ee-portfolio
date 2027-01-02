from __future__ import annotations

import argparse
import json
from pathlib import Path

from .examples import load
from .io import write_outputs
from .model import compare


def main() -> None:
    parser = argparse.ArgumentParser(description="Day-ahead charging schedule for a fleet of electric cars.")
    parser.add_argument("--config", type=Path, default=Path("examples/demo.json"))
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args()
    try:
        prices, fleet, config = load(args.config)
        summary = write_outputs(prices, fleet, config, compare(prices, fleet, config), args.out)
    except (OSError, ValueError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(summary["cases"], indent=2))


if __name__ == "__main__":
    main()
