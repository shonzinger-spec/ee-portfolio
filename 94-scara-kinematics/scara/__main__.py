from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import run


def main()->None:
    parser=argparse.ArgumentParser(description="Simulate 3-axis SCARA FK/IK and Cartesian path tracking")
    parser.add_argument("--input",type=Path,default=Path(__file__).resolve().parent.parent/"examples"/"path.json")
    parser.add_argument("--output",type=Path,default=Path("output"))
    parser.add_argument("--sample-period",type=float,default=0.01)
    args=parser.parse_args()
    print(json.dumps(run(args.input,args.output,args.sample_period),indent=2))


if __name__=="__main__": main()
