from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from .io import write_outputs
from .model import Config, simulate


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthetic tram battery/ultracapacitor energy model.")
    parser.add_argument("--config", type=Path, default=Path("examples/demo.json"))
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args()
    raw = json.loads(args.config.read_text())
    if "duty_segments" in raw:
        segments = raw.pop("duty_segments")
        dt = raw["dt_s"]
        pieces = []
        for seg in segments:
            count = seg["duration_s"]/dt
            if not np.isclose(count, round(count)):
                raise ValueError("each duty segment duration must be a multiple of dt_s")
            pieces.append(np.full(int(round(count)), seg["power_kw"], dtype=float))
        demand = np.concatenate(pieces)
    else:
        demand = np.asarray(raw.pop("power_demand_kw"), dtype=float)
    config = Config(**raw)
    print(json.dumps(write_outputs(config, demand, simulate(demand, config), args.out), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
