from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import write_outputs
from .solver import Config, simulate


def main() -> None:
    parser = argparse.ArgumentParser(description="2D TMz FDTD screening demo for a PEC enclosure with an aperture.")
    parser.add_argument("--config", type=Path, default=Path("examples/demo.json"))
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args()
    raw = json.loads(args.config.read_text())
    for name in ("enclosure", "source_xy"):
        raw[name] = tuple(raw[name])
    result = simulate(Config(**raw))
    print(json.dumps(write_outputs(result, args.out), indent=2))


if __name__ == "__main__":
    main()
