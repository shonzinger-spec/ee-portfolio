from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import write_outputs, write_study
from .solver import Config, simulate


def main() -> None:
    parser = argparse.ArgumentParser(description="2D TMz FDTD screening demo for a metal box with a gap.")
    parser.add_argument("--config", type=Path, default=Path("examples/demo.json"))
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    parser.add_argument("--study", action="store_true", help="also compare gap widths and frequencies (takes a few minutes)")
    args = parser.parse_args()
    try:
        config = Config(**json.loads(args.config.read_text()))
        summary = write_outputs(simulate(config, "none"), simulate(config), args.out)
    except (OSError, ValueError, TypeError) as error:
        parser.error(str(error))
    if args.study:
        write_study(config, args.out)
    print(json.dumps({k: v for k, v in summary.items() if k != "config"}, indent=2))
    if not summary["settled"]:
        print("warning: the field had not settled; raise max_steps")


if __name__ == "__main__":
    main()
