from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import load_moves, write_outputs


def main() -> None:
    parser = argparse.ArgumentParser(description="Plan synchronized rest-to-rest jerk-limited joint moves")
    parser.add_argument("--input", type=Path, default=Path(__file__).resolve().parent.parent/"examples"/"two_joint_move.json")
    parser.add_argument("--output", type=Path, default=Path("output"))
    parser.add_argument("--sample-period", type=float, default=0.002)
    parser.add_argument("--independent", action="store_true", help="let each joint keep its own shape instead of moving in a straight line")
    args = parser.parse_args()
    try:
        summary = write_outputs(load_moves(args.input), args.output, args.sample_period, not args.independent)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
