"""Tune and evaluate a synthetic uncertain-actuator loop-shaping controller."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from .model import (Controller, case_metrics, design_controller, load_scenario,
                    plant_frequency, synthetic_step)


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario",required=True)
    parser.add_argument("--output",default="output/design")
    args=parser.parse_args()
    name,base,cfg=load_scenario(args.scenario)
    design=design_controller(base,cfg)
    ctrl=design["controller"]
    out=Path(args.output); out.mkdir(parents=True,exist_ok=True)
    summary={"scenario":name,"controller_family":"K (s+z) / (s (s+p))",
             "controller":{"gain":ctrl.gain,"zero_rad_s":ctrl.zero_rad_s,"pole_rad_s":ctrl.pole_rad_s},
             "uncertainty_cases":len(design["cases"]),
             "finite_grid_weighted_hinf_proxy":design["weighted_hinf_proxy_grid"],
             "worst_phase_margin_deg":design["worst_phase_margin_deg"],
             "worst_gain_margin_db":design["worst_gain_margin_db"],
             "worst_sensitivity_peak":design["worst_sensitivity_peak"],
             "robust_crossover_min_rad_s":min(m["crossover_rad_s"] for m in design["metrics"]),
             "robust_crossover_max_rad_s":max(m["crossover_rad_s"] for m in design["metrics"]),
             "constraints_met":design["constraints_met"],
             "optimizer_success":design["optimizer_success"],
             "optimizer_message":design["optimizer_message"],
             "claim_boundary":"Sampled frequency grid and finite parameter cases only; not formal H-infinity synthesis or robust-stability proof."}
    with (out/"robust_cases.csv").open("w",newline="") as f:
        writer=csv.writer(f); writer.writerow(["case","stable","phase_margin_deg","gain_margin_db",
                                               "sensitivity_peak","weighted_sensitivity_norm_grid",
                                               "weighted_complementary_norm_grid","weighted_control_norm_grid",
                                               "crossover_rad_s","max_pole_real_part"])
        for m in design["metrics"]:
            writer.writerow([m["case"],m["stable"],m["phase_margin_deg"],m["gain_margin_db"],
                             m["sensitivity_peak"],m["weighted_sensitivity_norm_grid"],
                             m["weighted_complementary_norm_grid"],m["weighted_control_norm_grid"],
                             m["crossover_rad_s"],float(np.max(np.real(m["closed_loop_poles"])))])
    w=design["frequency_rad_s"]; s=1j*w
    with (out/"frequency_response.csv").open("w",newline="") as f:
        writer=csv.writer(f); writer.writerow(["frequency_rad_s","nominal_loop_magnitude_db",
                                               "nominal_loop_phase_deg","worst_sensitivity_magnitude",
                                               "worst_complementary_magnitude"])
        loops=[plant_frequency(c,s)*(ctrl.gain*(s+ctrl.zero_rad_s)/(s*(s+ctrl.pole_rad_s)))
               for c in design["cases"]]
        sens=[1/(1+l) for l in loops]; comp=[l/(1+l) for l in loops]
        phase=np.unwrap(np.angle(loops[0]))*180/np.pi
        writer.writerows(zip(w,20*np.log10(np.maximum(np.abs(loops[0]),1e-300)),phase,
                             np.max(np.abs(np.stack(sens)),axis=0),
                             np.max(np.abs(np.stack(comp)),axis=0)))
    times,response=synthetic_step(design["cases"][0],ctrl)
    outside=np.flatnonzero(np.abs(response-1.0)>.02)
    summary["nominal_step_final_value"] = float(response[-1])
    summary["nominal_step_peak_value"] = float(np.max(response))
    summary["nominal_step_2pct_settling_time_s"] = (
        float(times[outside[-1]+1]) if len(outside) and outside[-1]+1<len(times)
        else (None if len(outside) else 0.0))
    (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    with (out/"nominal_step.csv").open("w",newline="") as f:
        writer=csv.writer(f); writer.writerow(["time_s","output"]); writer.writerows(zip(times,response))
    _write_svg(out/"overview.svg",w,loops[0],sens,comp,times,response,name)
    ET.parse(out/"overview.svg")
    print(json.dumps(summary,indent=2))


def _write_svg(path:Path,w,loop,sens,comp,t,response,title:str)->None:
    width,height,left,right,top,bottom=1000,700,80,30,50,55
    panels=[(top,top+230),(top+300,height-bottom)]
    x=np.log10(w); xmin,xmax=float(x[0]),float(x[-1])
    lines=[]
    for legend_i,(values,label,color,panel,transform) in enumerate([
        (20*np.log10(np.maximum(np.abs(loop),1e-12)),"nominal open loop dB","#60a5fa",panels[0],lambda v:v),
        (20*np.log10(np.maximum(np.max(np.abs(np.stack(sens)),axis=0),1e-12)),"worst |S| dB","#34d399",panels[0],lambda v:v),
        (20*np.log10(np.maximum(np.max(np.abs(np.stack(comp)),axis=0),1e-12)),"worst |T| dB","#fbbf24",panels[0],lambda v:v),
    ]):
        ymin,ymax=-60,40
        pts=[]
        for xi,vi in zip(x,transform(values)):
            px=left+(width-left-right)*(xi-xmin)/(xmax-xmin)
            py=panel[1]-(vi-ymin)/(ymax-ymin)*(panel[1]-panel[0])
            pts.append(f"{px:.2f},{py:.2f}")
        lines.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="2"/>')
        lines.append(f'<text x="{left+8+legend_i*250}" y="{panel[0]+18}" fill="{color}" font-family="sans-serif">{label}</text>')
    tmax=float(t[-1]); ylo=min(-.1,float(np.min(response))); yhi=max(1.2,float(np.max(response)))
    step_top=panels[1][0]+22; step_bottom=height-bottom-20
    pts=[]
    for ti,yi in zip(t,response):
        px=left+(width-left-right)*ti/tmax; py=step_bottom-(yi-ylo)/(yhi-ylo)*(step_bottom-step_top)
        pts.append(f"{px:.2f},{py:.2f}")
    lines.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="#f472b6" stroke-width="2"/>')
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
         '<rect width="100%" height="100%" fill="#101827"/>',
         f'<text x="{left}" y="28" fill="#f8fafc" font-family="sans-serif" font-size="18">{title}</text>',
         f'<text x="{left}" y="{panels[0][0]-8}" fill="#cbd5e1" font-family="sans-serif">Open-loop / sensitivity magnitudes (dB), log frequency</text>',
         *lines,
         f'<text x="{left}" y="{panels[1][0]-8}" fill="#cbd5e1" font-family="sans-serif">Nominal unit-step response</text>',
         f'<text x="{left}" y="{height-14}" fill="#cbd5e1" font-family="sans-serif">Time (s)</text>',
         '</svg>']
    path.write_text("\n".join(svg)+"\n")


if __name__=="__main__": main()
