from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import load_config,run


def main()->None:
    parser=argparse.ArgumentParser(description="Plan synchronized multi-axis CNC line pulses with DDA")
    parser.add_argument("--input",type=Path,default=Path(__file__).resolve().parent.parent/"examples"/"path.json")
    parser.add_argument("--output",type=Path,default=Path("output"))
    args=parser.parse_args()
    try:
        machine,waypoints,feed,accel=load_config(args.input)
        summary=run(machine,waypoints,feed,accel,args.output)
    except (OSError,ValueError,KeyError,TypeError) as error:
        parser.error(f"cannot use {args.input}: {error}")
    print(json.dumps(summary,indent=2))
    for warning in summary["warnings"]:print(f"WARNING: {warning}")


if __name__=="__main__":main()
