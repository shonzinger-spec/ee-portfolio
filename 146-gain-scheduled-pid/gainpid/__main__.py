"""Run the scheduled-vs-fixed normalized pump controller simulation."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from .model import (build_schedule,interpolate_schedule,load_scenario,simulate)


def main()->None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario",required=True)
    parser.add_argument("--output",default="output/demo")
    args=parser.parse_args()
    name,cfg,segments,disturbances=load_scenario(args.scenario)
    scheduled=simulate(cfg,segments,disturbances)
    mid=float(np.mean([cfg.reference_min,cfg.reference_max]))
    fixed_gains=interpolate_schedule(build_schedule(cfg),mid)[:3]
    fixed=simulate(cfg,segments,disturbances,fixed_gains=fixed_gains)
    out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    columns=["time_s","reference_norm","flow_norm","actuator_norm","command_norm",
             "disturbance_norm","kp","ki","kd","unsaturated_command_norm"]
    with (out/"scheduled_trace.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(columns);w.writerows(scheduled["trace"])
    with (out/"fixed_trace.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(columns);w.writerows(fixed["trace"])
    sch=scheduled["schedule"]
    with (out/"gain_schedule.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["reference_norm","feedforward_norm","kp","ki","kd"])
        w.writerows(zip(sch.reference,sch.feedforward,sch.kp,sch.ki,sch.kd))
    summary={"scenario":name,"units":"all variables normalized; no physical pump units",
             "scheduled_pid_metrics":scheduled["metrics"],"fixed_midrange_pid_metrics":fixed["metrics"],
             "scheduled_reference_points":int(len(sch.reference)),
             "schedule_gain_ranges":{"kp":[float(sch.kp.min()),float(sch.kp.max())],
                                      "ki":[float(sch.ki.min()),float(sch.ki.max())],
                                      "kd":[float(sch.kd.min()),float(sch.kd.max())]},
             "claim_boundary":"Synthetic reduced-order plant and normalized values only; no hardware, safety, or industrial performance validation."}
    (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    _write_svg(out/"overview.svg",scheduled["trace"],fixed["trace"],name)
    ET.parse(out/"overview.svg")
    print(json.dumps(summary,indent=2))


def _write_svg(path:Path,scheduled:np.ndarray,fixed:np.ndarray,title:str)->None:
    width,height,left,right,top,bottom=980,600,75,25,55,45
    t=scheduled[:,0];tmax=float(t[-1]); panels=[(top,top+220),(top+300,height-bottom)]
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
           '<rect width="100%" height="100%" fill="#111827"/>',
           f'<text x="{left}" y="30" fill="#f9fafb" font-family="sans-serif" font-size="18">{title}</text>']
    def poly(values,color,panel,ylo,yhi):
        pts=[]
        for ti,vi in zip(t,values):
            x=left+(width-left-right)*ti/tmax
            y=panel[1]-(vi-ylo)/(yhi-ylo)*(panel[1]-panel[0])
            pts.append(f"{x:.2f},{y:.2f}")
        return f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="1.8"/>'
    parts.extend([f'<text x="{left}" y="{panels[0][0]-8}" fill="#cbd5e1" font-family="sans-serif">Reference and normalized flow</text>',
                  poly(scheduled[:,1],"#fbbf24",panels[0],0,1.4),
                  poly(scheduled[:,2],"#34d399",panels[0],0,1.4),
                  poly(fixed[:,2],"#60a5fa",panels[0],0,1.4),
                  f'<text x="{left+8}" y="{panels[0][0]+15}" fill="#fbbf24" font-family="sans-serif">reference</text>',
                  f'<text x="{left+120}" y="{panels[0][0]+15}" fill="#34d399" font-family="sans-serif">gain-scheduled flow</text>',
                  f'<text x="{left+320}" y="{panels[0][0]+15}" fill="#60a5fa" font-family="sans-serif">fixed PID flow</text>',
                  f'<text x="{left}" y="{panels[1][0]-8}" fill="#cbd5e1" font-family="sans-serif">Actuator command (normalized)</text>',
                  poly(scheduled[:,4],"#f472b6",panels[1],0,1),
                  poly(fixed[:,4],"#60a5fa",panels[1],0,1),
                  f'<text x="{left}" y="{height-12}" fill="#cbd5e1" font-family="sans-serif">Time (s)</text>','</svg>'])
    path.write_text("\n".join(parts)+"\n")


if __name__=="__main__":main()
