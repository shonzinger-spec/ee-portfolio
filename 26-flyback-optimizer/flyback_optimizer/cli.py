from __future__ import annotations

import argparse
import json
from pathlib import Path

from .design import DesignSpec, optimize, read_csv


def main() -> None:
    parser = argparse.ArgumentParser(description="Screen flyback core/gap/turns/wire combinations")
    parser.add_argument("--core-data", required=True, type=Path)
    parser.add_argument("--material-data", required=True, type=Path)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    spec = DesignSpec.from_json(args.spec)
    result = optimize(spec, read_csv(args.core_data), read_csv(args.material_data), args.core_data.parent)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(f"{result['status']}: {result['feasible_count']} feasible of {result['candidate_count']} candidates")
    if result["best"]:
        print(json.dumps(result["best"], indent=2))
    if result["status"] != "feasible":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
