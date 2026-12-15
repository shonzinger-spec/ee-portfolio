"""Run an uncontrolled-to-controlled Lorenz trajectory."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from .model import load_scenario,simulate


def main()->None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario",required=True)
    parser.add_argument("--output",default="output/demo")
    args=parser.parse_args()
    name,cfg=load_scenario(args.scenario);result=simulate(cfg);trace=result["trace"]
    out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    with (out/"trajectory.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["time_s","x","y","z","V_half_norm_squared",
                                     "control_input","controlled","analytical_Vdot"])
        for row in trace:
            w.writerow([*row[:6],int(row[6]),row[7]])
    summary={"scenario":name,"lorenz_parameters":{"sigma":cfg.sigma,"rho":cfg.rho,"beta":cfg.beta},
             "control_gain":cfg.damping_gain,"control_start_s":cfg.control_start_s,
             "sample_time_s":cfg.dt_s,**result["summary"],
             "claim_boundary":"Continuous-time proof assumes exact unsaturated feedback and exact Lorenz equations; simulation uses fixed-step RK4."}
    (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    _write_svg(out/"overview.svg",trace,name)
    ET.parse(out/"overview.svg")
    print(json.dumps(summary,indent=2))


def _write_svg(path:Path,trace,name:str)->None:
    width,height,left,right,top,bottom=1000,620,80,30,55,40
    t=trace[:,0];tmax=float(t[-1]);active=trace[:,6]>.5
    panels=[(top,top+225),(top+315,height-bottom)]
    def poly(values,color,panel,ymin,ymax):
        pts=[]
        for ti,yi in zip(t,values):
            x=left+(width-left-right)*ti/tmax
            y=panel[1]-(yi-ymin)/(ymax-ymin)*(panel[1]-panel[0])
            pts.append(f"{x:.2f},{y:.2f}")
        return f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="1.4"/>'
    xlim=max(float(abs(trace[:,1:4]).max()),1e-9)
    v_log=np.log10(trace[:,4]+1e-12)
    vmin=float(v_log.min());vmax=max(float(v_log.max()),vmin+1)
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
         '<rect width="100%" height="100%" fill="#111827"/>',
         f'<text x="{left}" y="28" fill="#f9fafb" font-family="sans-serif" font-size="18">{name}</text>',
         f'<text x="{left}" y="{panels[0][0]-8}" fill="#cbd5e1" font-family="sans-serif">Lorenz state trajectories; feedback starts at t={t[active][0]:.2f} s</text>',
         poly(trace[:,1],"#60a5fa",panels[0],-xlim,xlim),
         poly(trace[:,2],"#34d399",panels[0],-xlim,xlim),
         poly(trace[:,3],"#fbbf24",panels[0],-xlim,xlim),
         f'<text x="{left+8}" y="{panels[0][0]+16}" fill="#60a5fa" font-family="sans-serif">x</text>',
         f'<text x="{left+40}" y="{panels[0][0]+16}" fill="#34d399" font-family="sans-serif">y</text>',
         f'<text x="{left+72}" y="{panels[0][0]+16}" fill="#fbbf24" font-family="sans-serif">z</text>',
         f'<text x="{left}" y="{panels[1][0]-8}" fill="#cbd5e1" font-family="sans-serif">Lyapunov function V (log scale) and control input</text>',
         poly(v_log,"#f472b6",panels[1],vmin,vmax),
         f'<text x="{left+8}" y="{panels[1][0]+16}" fill="#f472b6" font-family="sans-serif">log10(V + 1e-12)</text>',
         f'<text x="{left}" y="{height-12}" fill="#cbd5e1" font-family="sans-serif">Time (s)</text>',
         '</svg>']
    path.write_text("\n".join(svg)+"\n")


if __name__=="__main__":main()
