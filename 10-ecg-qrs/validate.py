"""Synthetic-seed validation and figure generation."""
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from ecg_qrs import detect_qrs, generate_ecg


def score(reference: np.ndarray, detected: np.ndarray, tolerance_samples: int):
    available = set(map(int, detected))
    errors = []
    for ref in map(int, reference):
        if not available:
            break
        candidate = min(available, key=lambda sample: abs(sample-ref))
        if abs(candidate-ref) <= tolerance_samples:
            errors.append(candidate-ref)
            available.remove(candidate)
    tp = len(errors)
    fp = len(available)
    fn = len(reference)-tp
    return tp/(tp+fn) if tp+fn else 1., tp/(tp+fp) if tp+fp else 1., errors, fp, fn


def main():
    fs, tolerance_ms = 250., 150.
    truncated_misses = other_misses = 0
    seeds = range(5100, 5120)
    sensitivity_values, ppv_values, timing_values = [], [], []
    print("ECG QRS validation (synthetic only)")
    print("Configuration: fs=250 Hz, 20 traces, seeds=5100..5119, 150 ms matching window")
    print("Heart rate: 48 to 180 bpm in 20 equal steps")
    first_record = first_result = None
    for seed in seeds:
        record = generate_ecg(duration_s=20, sampling_hz=fs, seed=seed,
                              heart_rate_bpm=float(np.linspace(48, 180, 20)[seed-5100]),
                              mains_hz=50. if seed % 2 else 60., noise_scale=1.0)
        result = detect_qrs(record.voltage_mv, fs)
        sensitivity, ppv, errors, fp, fn = score(record.r_peaks_sample,
                                                  result.r_peaks_sample,
                                                  round(tolerance_ms*fs/1000))
        sensitivity_values.append(sensitivity)
        # A beat needs the QRS plus the integration delay after it to be detectable.
        for ref in record.r_peaks_sample:
            if np.min(np.abs(result.r_peaks_sample-ref)) > round(tolerance_ms*fs/1000):
                if len(record.voltage_mv)-ref <= round(.15*fs):
                    truncated_misses += 1
                else:
                    other_misses += 1
        ppv_values.append(ppv)
        timing_values.extend(errors)
        if first_record is None:
            first_record, first_result = record, result
    sens_mean = float(np.mean(sensitivity_values))
    ppv_mean = float(np.mean(ppv_values))
    median_error = float(np.median(np.abs(timing_values))*1000/fs)
    print(f"traces={len(sensitivity_values)}")
    print(f"METRIC sensitivity_mean {sens_mean:.4f}")
    print(f"METRIC positive_predictive_value_mean {ppv_mean:.4f}")
    print(f"METRIC median_absolute_timing_error_ms {median_error:.2f}")
    print(f"METRIC missed_beats_cut_off_by_record_end {truncated_misses}")
    print(f"METRIC other_missed_beats {other_misses}")
    out = Path(__file__).parent / "docs" / "img"
    out.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 1, figsize=(12, 6), sharex=True)
    axes[0].plot(first_record.time_s, first_record.voltage_mv, lw=.8, label="synthetic ECG")
    axes[0].scatter(first_record.time_s[first_record.r_peaks_sample],
                    first_record.voltage_mv[first_record.r_peaks_sample], s=18,
                    marker="x", label="reference R peaks")
    axes[0].scatter(first_record.time_s[first_result.r_peaks_sample],
                    first_record.voltage_mv[first_result.r_peaks_sample], s=60,
                    marker="o", facecolors="none", edgecolors="tab:red", label="detector")
    axes[0].set_ylabel("Voltage (mV)"); axes[0].legend(loc="upper right")
    axes[1].plot(first_record.time_s, first_result.integrated_signal, label="integrated derivative energy")
    axes[1].plot(first_record.time_s, first_result.threshold_trace, label="causal adaptive threshold")
    axes[1].set_ylabel("Feature (scaled)"); axes[1].set_xlabel("Time (s)"); axes[1].legend()
    fig.tight_layout(); fig.savefig(out / "ecg_detection.png", dpi=150); plt.close(fig)
    print("FIGURE docs/img/ecg_detection.png")
    return int(not (sens_mean >= .90 and ppv_mean >= .90))


if __name__ == "__main__":
    raise SystemExit(main())
