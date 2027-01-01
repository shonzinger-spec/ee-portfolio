from __future__ import annotations

import argparse
import csv
from dataclasses import replace
from pathlib import Path

from .model import Config, simulate

SIZING_AREAS_M2=(3.2,3.3,3.4,3.5,3.6)
SIZING_DAYS=60.0


def write_plot(path: Path, samples, cfg: Config) -> None:
    width,height,left,right=1000,460,80,40
    top,panel_h,gap=45,155,35
    xmax=max(s.time_h for s in samples) or 1
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
         '<rect width="100%" height="100%" fill="white"/>',
         '<text x="20" y="25" font-family="sans-serif" font-size="17">LEO orbit power balance and battery SOC</text>']
    panels=[("Battery SOC","soc",top,0.0,1.0),
            ("Solar / load power (W)",None,top+panel_h+gap,0.0,max(max(s.solar_power_w,s.load_power_w) for s in samples)*1.1)]
    for title,key,y0,ymin,ymax in panels:
        svg.append(f'<text x="{left}" y="{y0-10}" font-family="sans-serif" font-size="12">{title}</text>')
        svg.append(f'<rect x="{left}" y="{y0}" width="{width-left-right}" height="{panel_h}" fill="#f8fafc" stroke="#64748b"/>')
        lines=[(key,"#1769aa")] if key else [("solar_power_w","#d97706"),("load_power_w","#1769aa")]
        for attr,color in lines:
            pts=[]
            for s in samples:
                val=getattr(s,attr)
                x=left+s.time_h/xmax*(width-left-right)
                y=y0+panel_h-(val-ymin)/max(ymax-ymin,1e-9)*panel_h
                pts.append(f"{x:.2f},{y:.2f}")
            svg.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="1.3"/>')
    svg += [f'<text x="{left}" y="{height-8}" font-family="sans-serif" font-size="10" fill="#475569">Time (h), 0 to {xmax:g}. Orange: solar power. Blue: load. Circular {cfg.altitude_km:g} km orbit; array and battery are illustrative.</text>','</svg>']
    path.write_text("\n".join(svg)+"\n")


def run(out: Path,cfg: Config) -> dict[str,float]:
    orbits=[]
    samples,summary=simulate(cfg,orbits=orbits)
    out.mkdir(parents=True,exist_ok=True)
    with (out/"power_trace.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(samples[0].__dataclass_fields__.keys())
        for s in samples:w.writerow([int(s.in_eclipse) if isinstance(v,bool) else f"{v:.8g}" if isinstance(v,float) else v for v in s.__dict__.values()])
    (out/"summary.csv").write_text("metric,value\n"+"".join(f"{k},{v:.9g}\n" for k,v in summary.items()))
    with (out/"orbits.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(orbits[0].keys())
        for row in orbits:w.writerow([f"{v:.8g}" for v in row.values()])
    with (out/"sizing.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(("array_area_m2","orbit_plane","minimum_soc","unserved_load_wh","first_unserved_load_h"))
        for area in SIZING_AREAS_M2:
            for drift in (False,True):
                r=simulate(replace(cfg,solar_array_area_m2=area,plane_drift=drift,duration_days=SIZING_DAYS,dt_s=60.0))[1]
                w.writerow((area,"drifting" if drift else "fixed",f"{r['minimum_soc']:.4f}",f"{r['unserved_load_energy_wh']:.1f}",f"{r['first_unserved_load_h']:.1f}"))
    write_plot(out/"power_balance.svg",samples,cfg)
    return summary


def main() -> None:
    p=argparse.ArgumentParser(description="Integrate spacecraft solar generation, eclipse load, and battery SOC.")
    p.add_argument("--out",type=Path,default=Path("output"));p.add_argument("--altitude-km",type=float,default=550)
    p.add_argument("--inclination-deg",type=float,default=51.6);p.add_argument("--duration-days",type=float,default=7)
    p.add_argument("--dt",type=float,default=10);p.add_argument("--array-area-m2",type=float,default=3.4)
    p.add_argument("--raan-deg",type=float,default=0,help="orbit plane direction; changes the time in shadow")
    p.add_argument("--fixed-plane",action="store_true",help="keep the orbit plane and Sun still, the worst case from the default start")
    args=p.parse_args();cfg=Config(raan_deg=args.raan_deg,plane_drift=not args.fixed_plane,altitude_km=args.altitude_km,inclination_deg=args.inclination_deg,
                                  duration_days=args.duration_days,dt_s=args.dt,solar_array_area_m2=args.array_area_m2)
    try:cfg.validate()
    except ValueError as error:p.error(str(error))
    result=run(args.out,cfg)
    for k,v in result.items():print(f"{k}: {v:.6g}")
    if result["unserved_load_energy_wh"]>1e-6:print(f"POWER SHORTFALL: the battery first ran out after {result['first_unserved_load_h']:.1f} h")
    elif result["first_orbit_margin_wh"]<0:print("WARNING: the battery loses charge every orbit at the start; run longer to see whether it recovers")

if __name__=="__main__":main()
