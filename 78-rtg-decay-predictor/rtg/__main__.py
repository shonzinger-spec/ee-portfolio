from __future__ import annotations

import argparse
import csv
from pathlib import Path

from .model import Config, simulate


def write_plot(path: Path, rows) -> None:
    width,height,left,right=1000,440,75,40
    top,panel_h=50,310
    xmax=rows[-1]["year"] or 1
    series=[("Heat","heat_fraction","#1769aa"),
            ("Electrical power if parts never aged","electrical_fraction_without_aging","#059669"),
            ("Electrical power","electrical_power_fraction","#d97706")]
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
         '<rect width="100%" height="100%" fill="white"/>',
         f'<text x="20" y="26" font-family="sans-serif" font-size="17">RTG over {xmax:g} years: output compared with the start</text>',
         f'<rect x="{left}" y="{top}" width="{width-left-right}" height="{panel_h}" fill="#f8fafc" stroke="#64748b"/>']
    for name,key,color in series:
        pts=[]
        for row in rows:
            x=left+row["year"]/xmax*(width-left-right)
            y=top+panel_h-row[key]*panel_h
            pts.append(f"{x:.2f},{y:.2f}")
        svg.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="2"/>')
    for idx,(name,key,color) in enumerate(series):
        x=left+idx*260
        svg.append(f'<line x1="{x}" y1="{height-18}" x2="{x+24}" y2="{height-18}" stroke="{color}" stroke-width="3"/>')
        svg.append(f'<text x="{x+30}" y="{height-14}" font-family="sans-serif" font-size="11">{name}</text>')
    svg += [f'<text x="{left+5}" y="{top+14}" font-family="sans-serif" font-size="10">1.0</text>',
            f'<text x="{left+5}" y="{top+panel_h-4}" font-family="sans-serif" font-size="10">0.0</text>',
            '<text x="500" y="385" text-anchor="middle" font-family="sans-serif" font-size="11">Mission time (years), 0 at left. Thermocouple properties and aging are illustrative assumptions.</text>',
            '</svg>']
    path.write_text("\n".join(svg)+"\n")


def run(out: Path,cfg: Config) -> dict[str,float]:
    rows,summary=simulate(cfg)
    out.mkdir(parents=True,exist_ok=True)
    with (out/"mission_curve.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
    (out/"summary.csv").write_text("metric,value\n"+"".join(f"{k},{v:.9g}\n" for k,v in summary.items()))
    write_plot(out/"decay_curve.svg",rows)
    return summary


def main() -> None:
    p=argparse.ArgumentParser(description="Model Pu-238 activity, RTG heat, Seebeck drift, and electrical output.")
    p.add_argument("--out",type=Path,default=Path("output"));p.add_argument("--fuel-mass-kg",type=float,default=4)
    p.add_argument("--mission-years",type=float,default=50);p.add_argument("--half-life-years",type=float,default=87.7)
    p.add_argument("--initial-electric-w",type=float,default=120);p.add_argument("--step-years",type=float,default=0.1)
    args=p.parse_args();cfg=Config(fuel_mass_kg=args.fuel_mass_kg,mission_years=args.mission_years,
                                  pu238_half_life_years=args.half_life_years,initial_electrical_power_w=args.initial_electric_w,
                                  sample_interval_years=args.step_years)
    try:cfg.validate()
    except ValueError as error:p.error(str(error))
    result=run(args.out,cfg)
    for k,v in result.items():print(f"{k}: {v:.8g}")

if __name__=="__main__":main()
