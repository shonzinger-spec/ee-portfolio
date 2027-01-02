from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import csv
from .pa import default_pa
from .pipeline import evaluate_holdout, robustness
from .plots import write_plots
from .metrics import measure
from .signal import OFDMConfig, generate_ofdm


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthetic memory-polynomial PA and indirect-learning DPD demo")
    parser.add_argument("--output", type=Path, default=Path("output"))
    parser.add_argument("--iterations", type=int, default=5)
    parser.add_argument("--drive-rms", type=float, default=0.25, help="signal level; the amplifier stops at 1.0")
    parser.add_argument("--seed", type=int, default=88026)
    parser.add_argument("--signals", type=int, default=25, help="signals per row of robustness.csv")
    args = parser.parse_args()
    if args.iterations < 1 or args.signals < 1:
        parser.error("iterations and signals must be >= 1")
    train_cfg = OFDMConfig(seed=args.seed, drive_rms=args.drive_rms)
    validation_cfg = OFDMConfig(symbols=24, seed=args.seed + 1, drive_rms=args.drive_rms)
    try:
        train_cfg.validate()
    except ValueError as error:
        parser.error(str(error))
    args.output.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(args.output / ".mplconfig"))
    train = generate_ofdm(train_cfg)
    validation = generate_ofdm(validation_cfg)
    pa = default_pa()
    result = evaluate_holdout(train, validation, pa, iterations=args.iterations)
    baseline = result["baseline_validation_output"]
    corrected = result["dpd_validation_output"]
    model = result["model"]
    baseline_metrics = result["baseline_metrics"]
    dpd_metrics = result["dpd_metrics"]

    history_path = args.output / "adaptation_history.csv"
    with history_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=("iteration", "training_worst_aclr_db", "best_so_far"))
        writer.writeheader()
        writer.writerows(result["history"])
    with (args.output / "validation_iq_preview.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("sample_index", "reference_i", "reference_q", "pa_output_i", "pa_output_q", "dpd_output_i", "dpd_output_q"))
        for i in range(min(512, len(validation))):
            writer.writerow((i, validation[i].real, validation[i].imag, baseline[i].real, baseline[i].imag,
                             corrected[i].real, corrected[i].imag))
    coefficient_rows = []
    for delay in range(model.memory_depth if model else 0):
        for order_index, order in enumerate(model.orders):
            coefficient = model.coefficients[delay*len(model.orders)+order_index]
            coefficient_rows.append({"order": order, "delay": delay, "real": float(coefficient.real), "imag": float(coefficient.imag)})
    rows = robustness(pa, signals=args.signals)
    with (args.output / "robustness.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(rows[0])
        writer.writerows([f"{v:.2f}" if isinstance(v, float) else v for v in row.values()] for row in rows)
    metrics = {
        "correction_used": model is not None,
        "uncorrected_signal_leakage_db": measure(validation, validation).worst_aclr_db,
        "baseline_validation": baseline_metrics.__dict__,
        "dpd_validation": dpd_metrics.__dict__,
        "adaptation_history": result["history"],
        "coefficient_layout": coefficient_rows,
        "training_samples": len(train),
        "validation_samples": len(validation),
        "ofdm_fft_size": train_cfg.fft_size,
        "ofdm_cyclic_prefix": train_cfg.cyclic_prefix,
        "active_subcarriers_each_side": 30,
        "drive_rms": train_cfg.drive_rms,
        "qam": "seeded QPSK",
        "pa_model": pa.name,
        "pa_orders": pa.orders,
        "pa_memory_depth": pa.memory_depth,
        "validation_seed": validation_cfg.seed,
        "model_scope": "synthetic baseband memory-polynomial PA with batch indirect-learning LS DPD; held-out synthetic OFDM validation",
        "capture_snr_db": 45.0,
        "pa_input_limit": pa.input_limit,
        "peak_drive": float(abs(result["dpd_drive"]).max()),
        "limitations": ["PA coefficients are illustrative and not device-fitted", "no DAC/ADC or RF upconversion", "no thermal or bias memory", "ACLR masks are an educational adjacent-band definition", "no hardware or standard compliance was tested"],
    }
    (args.output / "summary.json").write_text(json.dumps(metrics, indent=2) + "\n")
    write_plots(args.output, baseline, corrected, validation, pa, baseline_metrics, dpd_metrics,
                train_cfg.fft_size)
    print(json.dumps(metrics, indent=2))
    if model is None:
        print("WARNING: no correction improved the amplifier, so none was applied")
    elif dpd_metrics.worst_aclr_db > baseline_metrics.worst_aclr_db - 10:
        print("WARNING: the correction helps little. The signal peaks are probably too large for the amplifier")


if __name__ == "__main__":
    main()
