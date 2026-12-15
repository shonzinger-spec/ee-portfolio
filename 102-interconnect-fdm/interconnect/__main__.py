from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import load_section,run


def main()->None:
    parser=argparse.ArgumentParser(description="Extract approximate multiconductor RLGC matrices with 2D FDM")
    parser.add_argument("--input",type=Path,default=Path(__file__).resolve().parent.parent/"examples"/"stack.json")
    parser.add_argument("--output",type=Path,default=Path("output"))
    args=parser.parse_args();section,length=load_section(args.input)
    print(json.dumps(run(section,length,args.output),indent=2))


if __name__=="__main__":main()
