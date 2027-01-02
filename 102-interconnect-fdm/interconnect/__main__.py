from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import load_section,run


def main()->None:
    parser=argparse.ArgumentParser(description="Extract approximate multiconductor RLGC matrices with 2D FDM")
    parser.add_argument("--input",type=Path,default=Path(__file__).resolve().parent.parent/"examples"/"stack.json")
    parser.add_argument("--output",type=Path,default=Path("output"))
    args=parser.parse_args()
    try:
        section,length=load_section(args.input);summary=run(section,length,args.output)
    except (OSError,ValueError,KeyError,TypeError) as error:
        parser.error(f"cannot use {args.input}: {error}")
    print(json.dumps(summary,indent=2))
    for warning in summary["warnings"]:print(f"WARNING: {warning}")


if __name__=="__main__":main()
