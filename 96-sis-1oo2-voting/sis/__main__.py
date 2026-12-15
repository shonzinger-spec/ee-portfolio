from __future__ import annotations

import argparse
import json
from pathlib import Path

from .simulation import simulate


def main()->None:
    parser=argparse.ArgumentParser(description="Synthetic educational 1oo2 sensor voting simulator; not certified")
    parser.add_argument("--input",type=Path,default=Path(__file__).resolve().parent.parent/"examples"/"scenarios.json")
    parser.add_argument("--output",type=Path,default=Path("output"))
    args=parser.parse_args()
    print(json.dumps(simulate(args.input,args.output),indent=2))


if __name__=="__main__":main()
