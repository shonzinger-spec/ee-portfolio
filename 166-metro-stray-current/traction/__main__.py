from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import write_outputs
from .model import Config, Segment, Train, run


def main() -> None:
    parser = argparse.ArgumentParser(description="Quasi-static DC metro-depot stray-current profile.")
    parser.add_argument("--config", type=Path, default=Path("examples/demo.json"))
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args()
    raw = json.loads(args.config.read_text())
    raw["train_return_points_km"] = tuple(raw["train_return_points_km"])
    raw["trains"] = tuple(Train(t["name"], t["initial_km"], t["speed_m_s"], t["start_s"],
                                tuple(Segment(**seg) for seg in t["schedule"])) for t in raw["trains"])
    config = Config(**raw)
    print(json.dumps(write_outputs(config, run(config), args.out), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
