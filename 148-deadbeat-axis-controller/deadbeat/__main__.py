"""Simulate the saturated, quantized deadbeat axis controller."""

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
    name,cfg,segments=load_scenario(args.scenario)
    result=simulate(cfg,segments)
    linear=simulate(cfg,segments,law="linear")
    out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    with (out/"axis_trace.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["time_s","position_reference_m","position_m","velocity_m_s",
                                     "raw_acceleration_m_s2","applied_acceleration_m_s2",
                                     "dac_counts","saturated"])
        for row in result["trace"]:
            w.writerow([*row[:6],int(row[6]),int(row[7])])
    summary={"scenario":name,"units":"synthetic SI-like units; not tied to hardware",
             **result["summary"],
             "clipped_linear_law_moves":linear["summary"]["moves"],
             "ideal_closed_loop_A_squared_zero":bool(_nilpotent(cfg)),
             "claim_boundary":"The two-update response holds only for moves small enough to stay within the acceleration limit. Longer moves take longer, and DAC steps leave a small residual."}
    (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    _write_svg(out/"overview.svg",result["trace"],name)
    ET.parse(out/"overview.svg")
    print(json.dumps(summary,indent=2))


def _nilpotent(cfg)->bool:
    from .model import deadbeat_gains,state_matrices
    A,B=state_matrices(cfg);K=deadbeat_gains(cfg)
    closed=A-B@K.reshape(1,2)
    return bool(np.allclose(closed@closed,0,atol=1e-11))


def _write_svg(path:Path,trace,name:str)->None:
    width,height,left,right,top,bottom=960,530,75,25,65,45
    t=trace[:,0];tmax=max(float(t[-1]),1e-9)
    top_panel=(top,top+185);bottom_panel=(top+255,height-bottom)
    def poly(values,color,panel,ylo,yhi):
        pts=[]
        for ti,vi in zip(t,values):
            x=left+(width-left-right)*ti/tmax
            y=panel[1]-(vi-ylo)/(yhi-ylo)*(panel[1]-panel[0])
            pts.append(f"{x:.2f},{y:.2f}")
        return f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="1.6"/>'
    rlo=float(trace[:,1].min());rhi=float(trace[:,1].max())
    ylo=min(float(trace[:,2].min()),rlo);yhi=max(float(trace[:,2].max()),rhi)
    pad=max((yhi-ylo)*.08,1e-6);ylo-=pad;yhi+=pad
    ulo=min(float(trace[:,5].min()),-1);uhi=max(float(trace[:,5].max()),1)
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
         '<rect width="100%" height="100%" fill="#111827"/>',
         f'<text x="{left}" y="28" fill="#f9fafb" font-family="sans-serif" font-size="18">{name}</text>',
         f'<text x="{left}" y="{top_panel[0]-8}" fill="#cbd5e1" font-family="sans-serif">Position and reference (m)</text>',
         poly(trace[:,1],"#fbbf24",top_panel,ylo,yhi),poly(trace[:,2],"#34d399",top_panel,ylo,yhi),
         f'<text x="{left+350}" y="{top_panel[0]+90}" fill="#fbbf24" font-family="sans-serif">reference</text>',
         f'<text x="{left+450}" y="{top_panel[0]+90}" fill="#34d399" font-family="sans-serif">position</text>',
         f'<text x="{left}" y="{bottom_panel[0]-8}" fill="#cbd5e1" font-family="sans-serif">Applied acceleration (m/s²); red = two-update request exceeds the limit</text>',
         poly(trace[:,5],"#60a5fa",bottom_panel,ulo,uhi)]
    saturated=np.flatnonzero(trace[:,7])
    for idx in saturated[::max(1,len(saturated)//100)]:
        x=left+(width-left-right)*t[idx]/tmax
        svg.append(f'<line x1="{x:.2f}" y1="{bottom_panel[0]}" x2="{x:.2f}" y2="{bottom_panel[1]}" stroke="#f87171" stroke-opacity=".2"/>')
    svg.extend([f'<text x="{left}" y="{height-12}" fill="#cbd5e1" font-family="sans-serif">Time (s)</text>','</svg>'])
    path.write_text("\n".join(svg)+"\n")


if __name__=="__main__":main()
