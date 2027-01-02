from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import write_outputs
from .model import compare_sizes, expand, load, simulate


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthetic tram battery/ultracapacitor energy model.")
    parser.add_argument("--config", type=Path, default=Path("examples/demo.json"))
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args()
    try:
        config, segments = load(args.config)
        result = simulate(expand(segments, config.dt_s), config)
        sizes = compare_sizes(config, segments)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    summary = write_outputs(config, result, sizes, args.out)
    print(json.dumps({k: v for k, v in summary.items() if k != "config"}, indent=2))


if __name__ == "__main__":
    main()
