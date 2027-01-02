from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import write_outputs
from .model import load, simulate


def main() -> None:
    parser = argparse.ArgumentParser(description="Wind turbine with a doubly fed generator and vector control.")
    parser.add_argument("--config", type=Path, default=Path("examples/demo.json"))
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args()
    try:
        config, segments = load(args.config)
        result = simulate(segments, config)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    summary = write_outputs(segments, result, config, args.out)
    print(json.dumps({k: v for k, v in summary.items() if k != "config"}, indent=2))


if __name__ == "__main__":
    main()
