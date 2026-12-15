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
    machine,waypoints,feed,accel=load_config(args.input)
    print(json.dumps(run(machine,waypoints,feed,accel,args.output),indent=2))


if __name__=="__main__":main()
