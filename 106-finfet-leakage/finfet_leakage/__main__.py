import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import FinFET,sweep


def main() -> None:
    parser=argparse.ArgumentParser(description="Educational sub-10-nm FinFET leakage profiler")
    parser.add_argument("--input",type=Path,default=Path(__file__).resolve().parent.parent/"examples"/"device.json")
    parser.add_argument("--output",type=Path,default=Path("output"))
    args=parser.parse_args();cfg=json.loads(args.input.read_text())
    base=FinFET(**cfg["device"]);rows=sweep(cfg["channel_lengths_nm"],cfg["temperatures_k"],base)
    args.output.mkdir(parents=True,exist_ok=True)
    with (args.output/"leakage_sweep.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    (args.output/"summary.json").write_text(json.dumps({"status":"illustrative reduced-order model",
      "rows":len(rows),"target_components":["subthreshold","source-drain WKB tunneling","gate direct WKB tunneling"],
      "best_case_static_power_w":min(r["static_power_w"] for r in rows),
      "worst_case_static_power_w":max(r["static_power_w"] for r in rows),
      "warning":"not a calibrated device model; see docs/model.md"},indent=2)+"\n")
    fig,ax=plt.subplots(figsize=(8,5))
    for temp in sorted(set(cfg["temperatures_k"])):
        subset=[r for r in rows if r["temperature_k"]==temp]
        ax.semilogy([r["channel_length_nm"] for r in subset],[r["static_power_w"]*1e6 for r in subset],marker="o",label=f"{temp:g} K")
    ax.set(xlabel="Channel length (nm)",ylabel="Static leakage power (µW)",title="Illustrative FinFET leakage vs. geometry and temperature")
    ax.grid(True,which="both",alpha=.3);ax.legend();fig.tight_layout();fig.savefig(args.output/"leakage_profile.png",dpi=160);plt.close(fig)
    print(json.dumps({"rows":len(rows),"output":str(args.output),"summary":json.loads((args.output/"summary.json").read_text())},indent=2))

if __name__=="__main__":main()
