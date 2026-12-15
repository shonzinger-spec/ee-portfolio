from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import load_config,run


def main()->None:
    parser=argparse.ArgumentParser(description="Simulate a synthetic cascaded two-tank flow/level system")
    parser.add_argument("--input",type=Path,default=Path(__file__).resolve().parent.parent/"examples"/"cascade.json")
    parser.add_argument("--output",type=Path,default=Path("output"))
    args=parser.parse_args();config,scenarios=load_config(args.input)
    print(json.dumps(run(config,scenarios,args.output),indent=2))


if __name__=="__main__":main()
