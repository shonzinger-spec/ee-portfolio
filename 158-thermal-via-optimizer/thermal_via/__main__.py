from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import write_outputs
from .model import Config, optimize, solve


def main() -> None:
    parser = argparse.ArgumentParser(description="Steady-state PCB thermal via-array screening optimizer.")
    parser.add_argument("--config", type=Path, default=Path("examples/demo.json"))
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args()
    raw = json.loads(args.config.read_text())
    raw["pad_center_xy"] = tuple(raw["pad_center_xy"])
    config = Config(**raw)
    config.validate()
    baseline = solve(config)
    optimized, history = optimize(config)
    report = write_outputs(config, baseline, optimized, history, args.out)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
