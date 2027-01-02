from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import load_config,run


def main()->None:
    parser=argparse.ArgumentParser(description="Simulate a synthetic cascaded two-tank flow/level system")
    parser.add_argument("--input",type=Path,default=Path(__file__).resolve().parent.parent/"examples"/"cascade.json")
    parser.add_argument("--output",type=Path,default=Path("output"))
    args=parser.parse_args()
    try:
        config,scenarios=load_config(args.input);summary=run(config,scenarios,args.output)
    except (OSError,ValueError,KeyError,TypeError) as error:
        parser.error(f"cannot use {args.input}: {error}")
    print(json.dumps(summary,indent=2))
    for report in summary["scenarios"]:
        for warning in report["warnings"]:print(f"WARNING: {report['scenario']}: {warning}")


if __name__=="__main__":main()
