from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import write_outputs
from .model import Config, Surface, run


def main() -> None:
    parser = argparse.ArgumentParser(description="Reduced-order wheel-slip traction cap simulation.")
    parser.add_argument("--config", type=Path, default=Path("examples/demo.json"))
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args()
    raw = json.loads(args.config.read_text())
    raw["surfaces"] = tuple(Surface(**s) for s in raw["surfaces"])
    config = Config(**raw)
    fixed = run(config, controlled=False)
    controlled = run(config, controlled=True)
    print(json.dumps(write_outputs(config, fixed, controlled, args.out), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
