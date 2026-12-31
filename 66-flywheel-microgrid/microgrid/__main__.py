from __future__ import annotations

import argparse
import csv
from pathlib import Path

from .model import Config, simulate, summarize


def write_svg(path: Path, rows: list[dict[str, float]]) -> None:
    width, height, left, top = 980, 440, 74, 45
    plot_w, plot_h = 850, 330
    fmin = min(r["bus_frequency_hz"] for r in rows)
    fmax = max(r["bus_frequency_hz"] for r in rows)
    pad = max(0.1 * (fmax - fmin), 0.005)
    fmin, fmax = fmin - pad, fmax + pad
    tmax = rows[-1]["time_s"]
    pts=[]
    for r in rows[::5]:
        x=left + r["time_s"] / tmax * plot_w
        y=top + (fmax-r["bus_frequency_hz"]) / (fmax-fmin) * plot_h
        pts.append(f"{x:.2f},{y:.2f}")
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
         '<rect width="100%" height="100%" fill="white"/>',
         '<text x="24" y="25" font-family="sans-serif" font-size="17">Grid-loss recovery: bus frequency and backup sequence</text>',
         f'<rect x="{left}" y="{top}" width="{plot_w}" height="{plot_h}" fill="#f8fafc" stroke="#64748b"/>',
         f'<polyline points="{" ".join(pts)}" fill="none" stroke="#1769aa" stroke-width="2"/>',
         f'<text x="{left+plot_w/2}" y="{top+plot_h+35}" text-anchor="middle" font-family="sans-serif">Time (s)</text>',
         f'<text x="20" y="{top+plot_h/2}" transform="rotate(-90 20 {top+plot_h/2})" text-anchor="middle" font-family="sans-serif">Bus frequency (Hz)</text>',
         f'<text x="{left+5}" y="{top-8}" font-family="sans-serif" font-size="11">{fmax:.3f} Hz</text>',
         f'<text x="{left+5}" y="{top+plot_h-5}" font-family="sans-serif" font-size="11">{fmin:.3f} Hz</text>',
         '<text x="74" y="420" font-family="sans-serif" font-size="11" fill="#475569">Illustrative simulation; frequency response is a reduced-order model.</text>',
         '</svg>']
    path.write_text("\n".join(svg)+"\n")


def run(out: Path, duration: float, dt: float) -> dict[str, float]:
    cfg=Config()
    samples=simulate(cfg, duration, dt)
    out.mkdir(parents=True, exist_ok=True)
    csv_path=out/"transient.csv"
    with csv_path.open("w", newline="") as f:
        w=csv.writer(f); w.writerow(samples[0].__dataclass_fields__.keys())
        # Every fifth step keeps the file small; the summary uses every step.
        for s in samples[::5]: w.writerow([f"{v:.9g}" if isinstance(v, float) else v for v in s.__dict__.values()])
    summary=summarize(samples)
    (out/"summary.csv").write_text("metric,value\n"+"".join(f"{k},{v:.9g}\n" for k,v in summary.items()))
    write_svg(out/"bus_frequency.svg", [s.__dict__ for s in samples])
    return summary


def main() -> None:
    p=argparse.ArgumentParser(description="Simulate flywheel-supported microgrid recovery.")
    p.add_argument("--out",type=Path,default=Path("output")); p.add_argument("--duration",type=float,default=40.0); p.add_argument("--dt",type=float,default=0.001)
    args=p.parse_args(); result=run(args.out,args.duration,args.dt)
    for k,v in result.items(): print(f"{k}: {v:.6g}")

if __name__ == "__main__": main()
