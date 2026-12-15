from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import csv
from .pa import default_pa
from .pipeline import evaluate_holdout
from .plots import write_plots
from .signal import OFDMConfig, generate_ofdm


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthetic memory-polynomial PA and indirect-learning DPD demo")
    parser.add_argument("--output", type=Path, default=Path("output"))
    parser.add_argument("--iterations", type=int, default=4)
    parser.add_argument("--seed", type=int, default=88026)
    args = parser.parse_args()
    if args.iterations < 1:
        parser.error("iterations must be >= 1")
    args.output.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(args.output / ".mplconfig"))
    train_cfg = OFDMConfig(symbols=32, seed=args.seed)
    validation_cfg = OFDMConfig(symbols=16, seed=args.seed + 1)
    train = generate_ofdm(train_cfg)
    validation = generate_ofdm(validation_cfg)
    pa = default_pa()
    result = evaluate_holdout(train, validation, pa, iterations=args.iterations,
                              fft_size=train_cfg.fft_size, cyclic_prefix=train_cfg.cyclic_prefix)
    baseline = result["baseline_validation_output"]
    corrected = result["dpd_validation_output"]
    model = result["model"]
    baseline_metrics = result["baseline_metrics"]
    dpd_metrics = result["dpd_metrics"]

    history_path = args.output / "adaptation_history.csv"
    with history_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=("iteration", "training_worst_aclr_db", "accepted"))
        writer.writeheader()
        writer.writerows(result["history"])
    with (args.output / "validation_iq_preview.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("sample_index", "reference_i", "reference_q", "pa_output_i", "pa_output_q", "dpd_output_i", "dpd_output_q"))
        for i in range(min(512, len(validation))):
            writer.writerow((i, validation[i].real, validation[i].imag, baseline[i].real, baseline[i].imag,
                             corrected[i].real, corrected[i].imag))
    coefficient_rows = []
    for delay in range(model.memory_depth):
        for order_index, order in enumerate(model.orders):
            coefficient = model.coefficients[delay*len(model.orders)+order_index]
            coefficient_rows.append({"order": order, "delay": delay, "real": float(coefficient.real), "imag": float(coefficient.imag)})
    metrics = {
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
        "limitations": ["PA coefficients are illustrative and not device-fitted", "no DAC/ADC or RF upconversion", "no thermal or bias memory", "ACLR masks are an educational adjacent-band definition", "no hardware or standard compliance was tested"],
    }
    (args.output / "summary.json").write_text(json.dumps(metrics, indent=2) + "\n")
    write_plots(args.output, baseline, corrected, validation, pa, baseline_metrics, dpd_metrics,
                train_cfg.fft_size, train_cfg.cyclic_prefix)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
