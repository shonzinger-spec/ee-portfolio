from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import write_outputs
from .model import load, optimize


def main() -> None:
    parser = argparse.ArgumentParser(description="Where thermal vias cool a chip most, in a steady-state board model.")
    parser.add_argument("--config", type=Path, default=Path("examples/demo.json"))
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args()
    try:
        config = load(args.config)
    except (OSError, ValueError, TypeError) as error:
        parser.error(str(error))
    summary = write_outputs(config, optimize(config), args.out)
    print(json.dumps({k: v for k, v in summary.items() if k != "config"}, indent=2))


if __name__ == "__main__":
    main()
