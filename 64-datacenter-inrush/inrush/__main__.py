from __future__ import annotations

import argparse
import bisect
import csv
import math
import re
import shutil
import subprocess
from pathlib import Path

RATED_MVA = 2.5
PRIMARY_LL_V = 13_800.0
FREQUENCY_HZ = 60.0
PHASES_DEG = tuple(range(0, 360, 30))
RESIDUAL_PU = (-0.8, 0.0, 0.8)


def rated_primary_current_a() -> float:
    return RATED_MVA * 1e6 / (math.sqrt(3) * PRIMARY_LL_V)


def rated_delta_winding_current_a() -> float:
    return rated_primary_current_a() / math.sqrt(3)


def build_deck(close_deg: float, residual_pu: float, data_path: Path) -> str:
    """Build a three-leg delta/wye equivalent with XSPICE hysteresis cores.

    The preconditioning switch opening time is varied as a residual-state proxy. It is
    not equivalent to a calibrated remanence value and requires model review.
    """
    if not 0 <= close_deg < 360:
        raise ValueError("close_deg must be in [0, 360)")
    if not -1 <= residual_pu <= 1:
        raise ValueError("residual_pu must be in [-1, 1]")
    close_s = 0.05  # exactly three 60 Hz cycles; source phase sets closing angle
    open_s = 0.02 + residual_pu * 0.005
    lines = ["* 2.5 MVA illustrative delta-wye transformer inrush", ".options method=gear reltol=2e-3 abstol=1e-7", ".param F=60",
             f"VAB sourceab 0 SIN(0 19516.2 {{F}} 0 0 {close_deg})", # delta winding line-line peak voltage
             f"VBC sourcebc 0 SIN(0 19516.2 {{F}} 0 0 {close_deg - 120})",
             f"VCA sourceca 0 SIN(0 19516.2 {{F}} 0 0 {close_deg + 120})",
             f"Vctl ctl 0 PWL(0 1 1u 1 {open_s:.9g} 1 {open_s + 1e-6:.9g} 0 50m 0 50.001m 1 100m 1)",
             "SAB sourceab ab ctl 0 inrush_sw", "SBC sourcebc bc ctl 0 inrush_sw", "SCA sourceca ca ctl 0 inrush_sw",
             ".model inrush_sw SW(Ron=1m Roff=1e6 Vt=0.5 Vh=0.01)",
             "RsrcAB ab xab 4.0", "RsrcBC bc xbc 4.0", "RsrcCA ca xca 4.0",
             "LleakAB xab p1 2m", "LleakBC xbc p2 2m", "LleakCA xca p3 2m"]
    # The source phase sets the closure angle. Current sign
    # follows the phase-leg orientation; secondary load is balanced wye.
    for n in range(1, 4):
        lines += [f"A{n} (p{n} 0) (f{n} 0) prim{n}",
                  f".model prim{n} lcouple(num_turns=500)",
                  f"A{n+3} (f{n} fb{n}) core{n}",
                  f".model core{n} core(mode=2 in_low=-1e6 in_high=1e6 out_lower_limit=-0.10 out_upper_limit=0.10 hyst=2.3 H_array=[-1e6 -1e5 0 1e5 1e6] B_array=[-1.5 -1.3 0 1.3 1.5] area=0.069 length=2.6)",
                  f"A{n+6} (s{n} 0) (fb{n} 0) sec{n}",
                  f".model sec{n} lcouple(num_turns=10.04)",
                  f"Rload{n} s{n} 0 0.0921"]
    lines += [
              ".control", "set noaskquit", "set wr_singlescale", "tran 10u 0.07",
              f"wrdata {data_path} v(xab) v(xbc) v(xca) i(VAB) i(VBC) i(VCA)", "quit", ".endc", ".end"]
    return "\n".join(lines) + "\n"


def read_wrdata(path: Path) -> list[list[float]]:
    rows = []
    for line in path.read_text().splitlines():
        vals = [float(x) for x in line.split()]
        if len(vals) >= 7 and all(math.isfinite(v) for v in vals):
            rows.append(vals[:7])
    if len(rows) < 20:
        raise RuntimeError(f"ngspice output has too few valid samples: {len(rows)}")
    return rows


def metrics(rows: list[list[float]], close_s: float) -> tuple[float, float]:
    after = [r for r in rows if r[0] >= close_s]
    if len(after) < 10:
        raise RuntimeError("no usable samples after energization")
    peak = max(max(abs(r[i]) for i in (4, 5, 6)) for r in after)
    # Use phase-to-neutral source voltage reconstructed from delta line values;
    # this is explicitly a source-side proxy rather than a site bus sag.
    nominal_branch_rms = PRIMARY_LL_V
    times = [r[0] for r in rows]
    dt = 20e-6
    sample_times = [close_s + n * dt for n in range(int((times[-1] - close_s) / dt) + 1)]
    sampled = []
    for t in sample_times:
        j = bisect.bisect_left(times, t)
        if j == 0 or j == len(rows):
            continue
        lo, hi = rows[j - 1], rows[j]
        frac = (t - lo[0]) / (hi[0] - lo[0]) if hi[0] != lo[0] else 0.0
        sampled.append([lo[c] + frac * (hi[c] - lo[c]) for c in range(1, 4)])
    window = int(round((1.0 / FREQUENCY_HZ) / dt))
    branch_min_rms = float("inf")
    for end in range(window, len(sampled) + 1):
        for col in range(3):
            rms = math.sqrt(sum(sampled[k][col] ** 2 for k in range(end - window, end)) / window)
            branch_min_rms = min(branch_min_rms, rms)
    if not math.isfinite(branch_min_rms):
        raise RuntimeError("simulation did not span a full post-closure RMS window")
    sag_pct = max(0.0, 100.0 * (1.0 - branch_min_rms / nominal_branch_rms))
    return peak, sag_pct


def run(out: Path, ngspice: str, limit: int | None = None) -> Path:
    exe = shutil.which(ngspice) or (ngspice if Path(ngspice).exists() else None)
    if not exe:
        raise FileNotFoundError(f"ngspice not found: {ngspice}")
    out.mkdir(parents=True, exist_ok=True)
    cases = [(p, r) for r in RESIDUAL_PU for p in PHASES_DEG]
    if limit is not None:
        if limit < 1:
            raise ValueError("cases must be positive")
        cases = cases[:limit]
    result_path = out / "sweep.csv"
    with result_path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["closure_angle_deg", "residual_state_proxy_pu", "peak_delta_winding_current_a", "peak_current_pu_of_delta_winding_rating", "source_voltage_sag_proxy_pct", "rated_delta_winding_current_a", "rated_primary_line_current_a"])
        for idx, (phase, residual) in enumerate(cases):
            stem = f"case_{idx:02d}_phase_{phase:03d}_resid_{residual:+.1f}"
            raw = out / f"{stem}.dat"
            deck = out / f"{stem}.cir"
            log = out / f"{stem}.log"
            deck.write_text(build_deck(phase, residual, Path(raw.name)))
            with log.open("w") as lf:
                proc = subprocess.run([exe, "-b", str(deck.resolve())], cwd=out.resolve(), stdout=lf, stderr=subprocess.STDOUT, text=True)
            log_text = log.read_text(errors="replace")
            if proc.returncode or "No. of Data Rows" not in log_text or not raw.exists():
                raise RuntimeError(f"ngspice failed for {stem}; see {log}")
            rows = read_wrdata(raw)
            close_s = 0.05
            peak, sag = metrics(rows, close_s)
            rated_winding = rated_delta_winding_current_a()
            rated_line = rated_primary_current_a()
            writer.writerow([phase, residual, f"{peak:.6f}", f"{peak/rated_winding:.6f}", f"{sag:.6f}", f"{rated_winding:.6f}", f"{rated_line:.6f}"])
    write_heatmap(out / "sag_heatmap.svg", result_path)
    return result_path


def write_heatmap(path: Path, csv_path: Path) -> None:
    with csv_path.open(newline="") as f:
        records = list(csv.DictReader(f))
    phases = sorted({int(r["closure_angle_deg"]) for r in records})
    residuals = sorted({float(r["residual_state_proxy_pu"]) for r in records})
    values = {(float(r["residual_state_proxy_pu"]), int(r["closure_angle_deg"])): float(r["source_voltage_sag_proxy_pct"]) for r in records}
    cell, left, top = 46, 100, 50
    width, height = left + cell * len(phases) + 20, top + cell * len(residuals) + 40
    vmax = max(values.values(), default=1.0) or 1.0
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<rect width="100%" height="100%" fill="white"/>',
           '<text x="12" y="24" font-family="sans-serif" font-size="16">Source-side voltage sag proxy (%) — illustrative ngspice sweep</text>']
    for j, phase in enumerate(phases):
        x = left + j * cell
        svg.append(f'<text x="{x+4}" y="{top-8}" font-family="sans-serif" font-size="10">{phase}°</text>')
    for i, residual in enumerate(residuals):
        y = top + i * cell
        svg.append(f'<text x="8" y="{y+25}" font-family="sans-serif" font-size="11">{residual:+.1f} pu*</text>')
        for j, phase in enumerate(phases):
            val = values[(residual, phase)]
            intensity = min(255, max(0, round(235 * val / vmax)))
            color = f"#{255:02x}{255-intensity:02x}{255-intensity:02x}"
            x = left + j * cell
            svg.append(f'<rect x="{x}" y="{y}" width="{cell-2}" height="{cell-2}" fill="{color}" stroke="#aaa"/>')
            svg.append(f'<text x="{x+4}" y="{y+22}" font-family="sans-serif" font-size="10">{val:.1f}</text>')
    svg.append(f'<text x="{left}" y="{height-8}" font-family="sans-serif" font-size="10">*residual-state initialization proxy; not calibrated remanent flux</text>')
    svg.append('</svg>')
    path.write_text("\n".join(svg) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("output"))
    parser.add_argument("--ngspice", default="ngspice")
    parser.add_argument("--cases", type=int, default=None, help="limit sweep for a quick smoke run")
    args = parser.parse_args()
    result = run(args.out, args.ngspice, args.cases)
    print(f"Wrote {result}")


if __name__ == "__main__":
    main()
