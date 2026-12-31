from __future__ import annotations

import argparse
import csv
from pathlib import Path

from .model import Config, simulate


def write_plot(path: Path, samples) -> None:
    width, height, left, right = 1000, 460, 75, 40
    top, panel_h, gap = 45, 155, 35
    x_max = max(s.time_days for s in samples) or 1
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<rect width="100%" height="100%" fill="white"/>',
           '<text x="20" y="20" font-family="sans-serif" font-size="17">Spacecraft solar array: Dual-EKF tracking demonstration</text>']
    panels = [("Degradation fraction", "true_degradation", "estimated_degradation", top, 0.0, max(0.05, max(s.true_degradation for s in samples) * 1.1)),
              ("MPP voltage (V)", "true_mpp_voltage_v", "estimated_mpp_voltage_v", top + panel_h + gap, min(s.true_mpp_voltage_v for s in samples if not s.eclipse) - 3, max(s.true_mpp_voltage_v for s in samples) + 3)]
    for title, truth_key, estimate_key, y0, ymin, ymax in panels:
        svg.append(f'<text x="{left}" y="{y0-10}" font-family="sans-serif" font-size="12">{title}</text>')
        svg.append(f'<rect x="{left}" y="{y0}" width="{width-left-right}" height="{panel_h}" fill="#f8fafc" stroke="#64748b"/>')
        for key, color in ((truth_key,"#1769aa"),(estimate_key,"#d97706")):
            pts=[]
            for s in samples:
                val=getattr(s,key)
                x=left+(s.time_days/x_max)*(width-left-right)
                if val is None or (title == "MPP voltage (V)" and s.eclipse):
                    continue
                y=y0+panel_h-(val-ymin)/max(ymax-ymin,1e-9)*panel_h
                pts.append(f"{x:.2f},{y:.2f}")
            svg.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="1.5"/>')
        svg.append(f'<text x="{left+5}" y="{y0+14}" font-family="sans-serif" font-size="10">{ymax:.3f}</text>')
        svg.append(f'<text x="{left+5}" y="{y0+panel_h-4}" font-family="sans-serif" font-size="10">{ymin:.3f}</text>')
    svg += [f'<text x="{left+5}" y="{height-8}" font-family="sans-serif" font-size="10" fill="#475569">Blue: synthetic plant truth; orange: estimated state. Eclipse samples omitted from MPP display.</text>', '</svg>']
    path.write_text("\n".join(svg)+"\n")


def run(out: Path, cfg: Config) -> dict[str, float]:
    sample_steps=max(1,round(86400/cfg.dt_s))
    samples,summary=simulate(cfg,sample_steps)
    out.mkdir(parents=True,exist_ok=True)
    with (out/"mission_trace.csv").open("w",newline="") as f:
        w=csv.writer(f); w.writerow(samples[0].__dataclass_fields__.keys())
        for s in samples: w.writerow(["" if v is None else int(v) if isinstance(v,bool) else f"{v:.8g}" if isinstance(v,float) else v for v in s.__dict__.values()])
    (out/"summary.csv").write_text("metric,value\n"+"".join(f"{k},{v:.9g}\n" for k,v in summary.items()))
    write_plot(out/"dual_ekf.svg",samples)
    return summary


def main() -> None:
    p=argparse.ArgumentParser(description="Simulate MPP tracking and slow solar-array degradation with two scalar EKFs.")
    p.add_argument("--out",type=Path,default=Path("output")); p.add_argument("--duration-days",type=float,default=365)
    p.add_argument("--dt",type=float,default=300); p.add_argument("--seed",type=int,default=74026)
    args=p.parse_args(); cfg=Config(duration_days=args.duration_days,dt_s=args.dt,seed=args.seed)
    result=run(args.out,cfg)
    for k,v in result.items(): print(f"{k}: {v:.6g}")

if __name__ == "__main__": main()
